"""Deterministic rule ranking of PR-3's authorized, hydrated candidates only."""

import logging
import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from time import perf_counter

from .config import MemoryConfig, load_memory_config
from .contracts import MemoryQueryPlan, MemoryRerankResult, MemoryRetrievalResult, RankedMemory, TopicRoutingResult
from .coverage import CoverageChecker

logger = logging.getLogger(__name__)
_TASK_TYPES = {
    "task_continuation": {"active_task", "episodic"},
    "summarization": {"active_task", "episodic"},
    "fact_lookup": {"core_profile"},
    "recommendation": {"constraint", "core_profile"},
}


def _unit(value) -> float:
    try:
        value = float(value)
        return min(1.0, max(0.0, value)) if math.isfinite(value) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _positive(value) -> float:
    try:
        value = float(value)
        return max(0.0, value) if math.isfinite(value) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _terms(text: str) -> set[str]:
    # English whole words and Chinese bigrams; never nut-in-minutes matches.
    text = text.casefold()
    words = set(re.findall(r"[a-z0-9]+", text))
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        words.update(run[i : i + 2] for i in range(max(1, len(run) - 1)))
    return words


class MemoryReranker:
    """Consumes trusted PR-3 output, not raw LLM IDs or a permission boundary.

    topic_ids_by_memory must be supplied from authorized TopicLinks by a trusted
    caller. It is optional: PR-3 does not currently hydrate links. No attributes
    that could perform lazy queries are accessed. Pass the same aware `now` for
    reproducibility; default is the current UTC instant.
    """

    def __init__(self, config: MemoryConfig | None = None):
        self.config = config or load_memory_config()

    def rerank(
        self,
        plan: MemoryQueryPlan,
        retrieval_result: MemoryRetrievalResult,
        routing_result: TopicRoutingResult | None = None,
        *,
        now: datetime | None = None,
        topic_ids_by_memory: Mapping[object, Sequence[int]] | None = None,
    ) -> MemoryRerankResult:
        start = perf_counter()
        config = self.config
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        routing = routing_result or TopicRoutingResult()
        direct = set(routing.selected_topic_ids) - set(routing.parent_topic_ids)
        parents = set(routing.parent_topic_ids)
        authorized = direct | parents
        # Read only already hydrated scalar fields, never deferred ORM properties.
        hydrated = {}
        for memory in retrieval_result.memories[: config.postprocess_max_candidates]:
            fields = vars(memory)
            if "raw" in fields and "id" in fields:
                hydrated.setdefault(fields["id"], fields)
        hits = {}
        for hit in retrieval_result.hits[: config.postprocess_max_candidates]:
            if hit.memory_id in hydrated:
                hits.setdefault(hit.memory_id, hit)
        max_fused = max((_positive(h.score) for h in hits.values()), default=0)
        query_terms = _terms(" ".join((plan.query, *plan.explicit_entities))[: config.retrieval_query_chars])
        candidates = []
        oversized = False
        for pk, hit in hits.items():
            fields = hydrated[pk]
            text = fields["raw"]
            if not isinstance(text, str) or not text.strip():
                continue
            if len(text) > config.context_max_memory_chars:
                oversized = True
                continue
            topics = tuple(sorted(set((topic_ids_by_memory or {}).get(pk, ())) & authorized))
            conflicts = tuple(
                sorted(
                    (
                        other
                        for other in hits
                        if other != pk
                        and (fields.get("supersedes_id") == other or hydrated[other].get("supersedes_id") == pk)
                    ),
                    key=str,
                )
            )
            candidate = RankedMemory(
                pk,
                text,
                fields.get("memory_type", "unclassified"),
                hit,
                topic_ids=topics,
                conflict_memory_ids=conflicts,
            )
            coverage = CoverageChecker().check(plan, (candidate,))
            slot_relevance = float(any(s.evidence_memory_ids for s in coverage.slots))
            content_relevance = len(query_terms & _terms(text)) / max(1, len(query_terms))
            topic_relevance = (
                1.0
                if direct.intersection(topics)
                else config.rerank_parent_credit
                if parents.intersection(topics)
                else 0.0
            )
            relevant = bool(slot_relevance or content_relevance or topic_relevance)
            kind = candidate.memory_type
            preferred = set(plan.preferred_types) | _TASK_TYPES.get(plan.task_kind, set())
            type_relevance = float(kind in preferred and relevant)
            temporal = 0.0
            if relevant and kind in {"active_task", "episodic"}:
                updated = fields.get("updated_at") or fields.get("created_at")
                if isinstance(updated, datetime) and updated.tzinfo is not None:
                    age = max(0.0, (instant - updated).total_seconds() / 86400)
                    half_life = (
                        config.active_task_half_life_days if kind == "active_task" else config.episodic_half_life_days
                    )
                    temporal = 2 ** (-age / half_life)
            features = {
                "retrieval_relevance": _positive(hit.score) / max_fused
                if max_fused
                else 1 / max(1, _positive(hit.rank)),
                "content_relevance": content_relevance,
                "slot_relevance": slot_relevance,
                "topic_relevance": topic_relevance,
                "type_relevance": type_relevance,
                "temporal_relevance": temporal,
                "importance": _unit(fields.get("importance")) if relevant else 0.0,
                "confidence": _unit(fields.get("confidence")) if relevant else 0.0,
            }
            weights = {
                "retrieval_relevance": config.rerank_retrieval_weight,
                "content_relevance": config.rerank_content_weight,
                "slot_relevance": config.rerank_slot_weight,
                "topic_relevance": config.rerank_topic_weight,
                "type_relevance": config.rerank_type_weight,
                "temporal_relevance": config.rerank_temporal_weight,
                "importance": config.rerank_importance_weight,
                "confidence": config.rerank_confidence_weight,
            }
            features["base_score"] = sum(features[name] * weight for name, weight in weights.items())
            candidates.append(replace(candidate, score_components=tuple(features.items())))
        # Greedy diversity penalty is soft, never a per-topic exclusion quota.
        ranked, duplicates, facts = [], [], set()
        topic_counts = Counter()
        while candidates:

            def adjusted(memory):
                repeats = max((topic_counts[t] for t in memory.topic_ids), default=0)
                return dict(memory.score_components)["base_score"] - config.rerank_diversity_weight * repeats

            best = min(candidates, key=lambda m: (-adjusted(m), _positive(m.hit.rank), str(m.memory_id)))
            candidates.remove(best)
            fact = " ".join(best.text.split()).casefold()
            if fact in facts and not best.conflict_memory_ids:
                duplicates.append(best.memory_id)
                continue
            facts.add(fact)
            score = adjusted(best)
            ranked.append(
                replace(
                    best,
                    score_components=(
                        *best.score_components,
                        ("diversity_penalty", dict(best.score_components)["base_score"] - score),
                        ("final_score", score),
                    ),
                )
            )
            topic_counts.update(best.topic_ids)
        degraded = list(retrieval_result.degraded_sources)
        if oversized:
            degraded.append("oversized_memory")
        if len(retrieval_result.hits) > config.postprocess_max_candidates:
            degraded.append("candidate_limit")
        if config.observability:
            logger.info(
                "memory_candidate_count=%d memory_reranked_count=%d memory_rerank_latency_ms=%.2f",
                len(hits),
                len(ranked),
                (perf_counter() - start) * 1000,
            )
        return MemoryRerankResult(tuple(ranked), tuple(dict.fromkeys(degraded)), tuple(duplicates))
