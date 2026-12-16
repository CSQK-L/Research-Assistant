"""Single preplanned Memory recall batch; no LLM, prompt builder or Chat dispatch."""

import logging
import math
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from time import perf_counter

import requests
from asgiref.sync import sync_to_async
from django.db import DatabaseError, transaction
from django.db.models import (
    Case,
    CharField,
    Exists,
    F,
    FloatField,
    Func,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Value,
    When,
)
from django.utils import timezone
from openai import APIError
from pgvector.django import CosineDistance
from tenacity import RetryError

from khoj.database.adapters import get_default_search_model
from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import Agent, KhojUser, MemoryTopic, MemoryTopicLink, SearchModelConfig, UserMemory
from khoj.utils import state

from .bm25 import MemoryBM25Unavailable, bm25_candidates
from .config import MemoryConfig, load_memory_config
from .contracts import MemoryHit, MemoryQueryPlan, MemoryRetrievalMode, MemoryRetrievalResult, TopicRoutingResult
from .query_analyzer import evidence_contains
from .rank_fusion import reciprocal_rank_fusion

logger = logging.getLogger(__name__)


def select_memory_search_queries(
    plan: MemoryQueryPlan, routing: TopicRoutingResult, *, query_chars: int
) -> tuple[str, str]:
    """Consume the analyzer's grounded entity query, never arbitrary alternatives.

    The analyzer emits the original query followed by a joined entity query.
    Only use that exact entity query when it adds context absent from the input
    and both reference resolution and routing are unambiguous. Explicit inputs
    retain their full wording. Topic IDs/paths are scope, not query evidence.
    """
    semantic = next((q.strip() for q in plan.retrieval_queries if q.strip()), plan.query)[:query_chars]
    lexical = plan.query[:query_chars]
    keywords = " ".join(plan.explicit_entities[:16]).strip()
    if (
        keywords
        and keywords in plan.retrieval_queries
        and not plan.unresolved_references
        and not routing.ambiguous_topic_paths
        and any(not evidence_contains(plan.query, entity) for entity in plan.explicit_entities[:16])
    ):
        lexical = keywords[:query_chars]
        # Put the resolved target first so the existing length bound cannot
        # discard it. One semantic query/embedding is shared with fallback.
        semantic = f"{keywords}\n{semantic}"[:query_chars]
    return semantic, lexical


def authorized_memory_queryset(*, user: KhojUser, agent: Agent | None, now: datetime) -> QuerySet[UserMemory]:
    """One ACL/validity policy, reapplied before every channel and hydration.

    None and the persisted Khoj default use the established cross-agent reader
    policy. Agent objects are reloaded, so supplied name/privacy cannot spoof it.
    Validity is a half-open [valid_from, valid_to) interval; NULL is unbounded.
    """
    if timezone.is_naive(now):
        raise ValueError("now must be timezone-aware")
    _, actual = MemoryTopicAdapters._scope(user, agent)
    queryset = UserMemory.objects.filter(user_id=user.pk, status=UserMemory.Status.ACTIVE)
    if actual is not None:
        queryset = queryset.filter(agent_id=actual.pk)
    return queryset.filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now),
        Q(valid_to__isnull=True) | Q(valid_to__gt=now),
        Q(expires_at__isnull=True) | Q(expires_at__gt=now),
    )


def scoped_memory_queryset(
    queryset: QuerySet[UserMemory], *, user: KhojUser, agent: Agent | None, topic_ids: Sequence[int]
) -> QuerySet[UserMemory]:
    """Validate topic identity AND exact link ownership, even for default readers.

    EXISTS avoids duplicates and ensures a corrupted link cannot cross scopes.
    The persisted default agent is normalized just as PR-1's memory_agent_scope.
    """
    scope, actual = MemoryTopicAdapters._scope(user, agent)
    topics = MemoryTopic.objects.filter(user_id=user.pk, status=MemoryTopic.Status.ACTIVE, pk__in=topic_ids)
    if actual:
        topics = topics.filter(agent_id=actual.pk, scope_key=scope)
    default_id = Agent.objects.filter(name="Khoj").values_list("pk", flat=True).first()
    links = MemoryTopicLink.objects.filter(
        memory_id=OuterRef("pk"), topic_id__in=topics.values("pk"), topic__user_id=user.pk
    )
    default_memory = Q(memory__agent_id__isnull=True)
    if default_id is not None:
        default_memory |= Q(memory__agent_id=default_id)
    custom_scope = Q(topic__agent_id=F("memory__agent_id")) & Q(
        topic__scope_key=Func(Value("agent:"), F("memory__agent_id"), function="CONCAT", output_field=CharField())
    )
    if default_id is not None:
        custom_scope &= ~Q(memory__agent_id=default_id)
    links = links.filter(
        (default_memory & Q(topic__agent_id__isnull=True, topic__scope_key="user-default")) | custom_scope
    )
    return queryset.filter(Exists(links))


def structured_candidates(
    base: QuerySet[UserMemory], scoped: QuerySet[UserMemory], *, plan: MemoryQueryPlan, max_results: int
) -> tuple[MemoryHit, ...]:
    if plan.task_kind == "smalltalk":
        return ()
    types = set(plan.preferred_types) & {"constraint", "active_task", "core_profile"}
    slots = set(plan.required_slots)
    if slots & {"constraints", "dietary_constraints", "allergy_constraints"}:
        types.add("constraint")
    if slots & {"current_progress", "pending_tasks", "completed_work", "project_changes"}:
        types.add("active_task")
    if slots & {"profile", "preferences"}:
        types.add("core_profile")
    if plan.include_global_constraints:
        types.add("constraint")
    if not types:
        return ()
    constraint_relevance = Q()
    if slots & {"dietary_constraints", "allergy_constraints"}:
        constraint_relevance = Q(
            # PostgreSQL word boundaries (\m/\M), not Python's \b.
            # Chinese evidence stays substring-based; English uses whole
            # words and controlled forms so e.g. minutes cannot match nut.
            raw__iregex=(
                r"过敏|花生|坚果|饮食|素食|乳糖|麸质|"
                r"\m(?:(?:pea|wal|hazel|chest|coco|butter|dough|do)?nuts?|nutmegs?|"
                r"allerg(?:y|ies|ic|ens?)|diets?|dietary|vegan(?:s|ism)?|lactose|gluten)\M"
            )
        )
    typed = scoped.filter(memory_type__in=types)
    if constraint_relevance:
        typed = typed.filter(~Q(memory_type="constraint") | constraint_relevance)
    relevant = Q(pk__in=typed.values("pk"))
    if plan.include_global_constraints:
        constraints = base.filter(constraint_relevance, memory_type="constraint")
        relevant |= Q(pk__in=constraints.values("pk"))
    rows = (
        base.filter(relevant)
        .annotate(
            type_priority=Case(
                When(memory_type="constraint", then=Value(0)),
                When(memory_type="active_task", then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("type_priority", F("importance").desc(nulls_last=True), "-updated_at", "pk")
        .values_list("pk", flat=True)[:max_results]
    )
    return tuple(MemoryHit(pk, "structured", rank) for rank, pk in enumerate(rows, 1))


def dense_candidates(
    queryset: QuerySet[UserMemory], *, embedding: Sequence[float], model: SearchModelConfig, max_results: int
) -> tuple[MemoryHit, ...]:
    """CASE guards evaluation: optimizer filter reordering cannot mix dimensions."""
    dims = len(embedding)
    queryset = queryset.alias(embedding_dims=Func("embeddings", function="vector_dims", output_field=IntegerField()))
    compatible = Q(search_model_id=model.pk, embedding_dims=dims)
    distance = Case(
        When(compatible, then=CosineDistance("embeddings", embedding)), default=Value(None), output_field=FloatField()
    )
    threshold = model.bi_encoder_confidence_threshold
    with transaction.atomic(using=queryset.db):
        rows = (
            queryset.filter(compatible)
            .annotate(distance=distance)
            .filter(distance__lte=threshold if threshold is not None else math.inf)
            .order_by("distance", "pk")
            .values_list("pk", "distance")[:max_results]
        )
        return tuple(MemoryHit(pk, "dense", rank, float(score)) for rank, (pk, score) in enumerate(rows, 1))


class MemoryRetriever:
    def __init__(self, config: MemoryConfig | None = None):
        self.config = config

    async def retrieve(
        self, *, user, agent, plan: MemoryQueryPlan, routing_result: TopicRoutingResult, now: datetime | None = None
    ) -> MemoryRetrievalResult:
        return await sync_to_async(self.retrieve_sync, thread_sensitive=True)(
            user=user, agent=agent, plan=plan, routing_result=routing_result, now=now
        )

    def retrieve_sync(
        self, *, user, agent, plan: MemoryQueryPlan, routing_result: TopicRoutingResult, now: datetime | None = None
    ) -> MemoryRetrievalResult:
        start = perf_counter()
        config = self.config or load_memory_config()
        requested = MemoryRetrievalMode(config.retrieval_mode).value
        instant = now or timezone.now()
        base = authorized_memory_queryset(user=user, agent=agent, now=instant)
        if plan.task_kind == "smalltalk":
            return MemoryRetrievalResult(requested_mode=requested, actual_mode="none")
        # All scopes/quotas are chosen BEFORE any body candidate query.
        has_topics = bool(routing_result.selected_topic_ids)
        scoped = (
            scoped_memory_queryset(base, user=user, agent=agent, topic_ids=routing_result.selected_topic_ids)
            if has_topics
            else base
        )
        unlinked = base.filter(topic_links__isnull=True)
        needs_global = routing_result.fallback_needed or bool(plan.unresolved_references) or not has_topics
        needs_unlinked = has_topics and not needs_global and unlinked.exists()
        fallback = needs_global or needs_unlinked
        fallback_scope = base if needs_global else unlinked
        # An unmatched topic is not permission to reserve unrelated profiles or
        # tasks globally. Only the plan's explicit global constraints may do so.
        structured_scope = scoped if has_topics else base.none()
        structured = structured_candidates(base, structured_scope, plan=plan, max_results=config.structured_top_k)
        channels, degraded, succeeded = [], [], []
        counts = [("structured", len(structured))]
        semantic, lexical = select_memory_search_queries(plan, routing_result, query_chars=config.retrieval_query_chars)
        embedding = model = None
        dense_enabled = requested in ("vector", "hybrid") and bool(semantic.strip())
        if dense_enabled:
            try:
                model = get_default_search_model()
                provider = (state.embeddings_model or {}).get(model.name)
                if provider is None:
                    raise RuntimeError("Memory embedding model unavailable")
                embedding = list(provider.embed_query(semantic))
                if not embedding or any(not math.isfinite(float(v)) for v in embedding):
                    raise RuntimeError("Invalid query embedding")
                hits = dense_candidates(scoped, embedding=embedding, model=model, max_results=config.dense_top_k)
                channels.append(hits)
                counts.append(("dense", len(hits)))
                succeeded.append("vector")
            except (DatabaseError, requests.RequestException, APIError, RetryError, RuntimeError) as error:
                degraded.append("dense")
                logger.warning("Memory dense unavailable (%s)", type(error).__name__)
        if requested in ("bm25", "hybrid") and lexical.strip():
            try:
                hits = bm25_candidates(
                    scoped, query=lexical, max_results=config.bm25_top_k, query_chars=config.retrieval_query_chars
                )
                channels.append(hits)
                counts.append(("bm25", len(hits)))
                succeeded.append("bm25")
            except MemoryBM25Unavailable:
                if config.index_strict:
                    raise
                degraded.append("bm25")
        # No topics: the primary global queries already supply fallback. Never
        # repeat that query or count its identical ranking as a second RRF vote.
        if fallback and has_topics:
            try:
                if dense_enabled and embedding is not None and "vector" in succeeded:
                    hits = dense_candidates(
                        fallback_scope, embedding=embedding, model=model, max_results=config.fallback_top_k
                    )
                elif "bm25" in succeeded:
                    hits = bm25_candidates(
                        fallback_scope,
                        query=lexical,
                        max_results=config.fallback_top_k,
                        query_chars=config.retrieval_query_chars,
                    )
                else:
                    hits = ()
                channels.append(tuple(replace(h, source="fallback") for h in hits))
                counts.append(("fallback", len(hits)))
            except (DatabaseError, MemoryBM25Unavailable) as error:
                if config.index_strict and isinstance(error, MemoryBM25Unavailable):
                    raise
                degraded.append("fallback")
        fused = reciprocal_rank_fusion(
            channels,
            k=config.rrf_k,
            top_k=config.final_top_k,
            structured_hits=structured,
            structured_reserved=config.structured_reserved,
        )
        # Reload current ACL and current validity, and fetch bodies only once.
        hydration_now = instant if now is not None else timezone.now()
        hydrated = authorized_memory_queryset(user=user, agent=agent, now=hydration_now).filter(
            pk__in=[h.memory_id for h in fused]
        )
        by_id = {m.pk: m for m in hydrated}
        hits = tuple(replace(h, rank=rank) for rank, h in enumerate((h for h in fused if h.memory_id in by_id), 1))
        actual = (
            "hybrid"
            if set(succeeded) == {"vector", "bm25"}
            else succeeded[0]
            if succeeded
            else "structured"
            if hits
            else "none"
        )
        result = MemoryRetrievalResult(
            hits=hits,
            memories=tuple(by_id[h.memory_id] for h in hits),
            requested_mode=requested,
            actual_mode=actual,
            degraded_sources=tuple(degraded),
            source_counts=tuple(counts),
            fallback_used=fallback,
            filtered_count=len(fused) - len(hits),
            retrieval_latency_ms=(perf_counter() - start) * 1000,
        )
        if config.observability:
            logger.info(
                "Memory requested_mode=%s actual_mode=%s source_counts=%s fallback=%s fused_count=%d filtered_count=%d latency_ms=%.2f degraded=%s",
                requested,
                actual,
                result.source_counts,
                fallback,
                len(hits),
                result.filtered_count,
                result.retrieval_latency_ms,
                result.degraded_sources,
            )
        return result
