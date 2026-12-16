"""Scoped, conservative fact changes and optimistic in-place manual updates."""

import math
import re

from asgiref.sync import sync_to_async
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from khoj.database.adapters import ConversationAdapters, aget_default_search_model
from khoj.database.adapters.memory import MemoryTopicAdapters, memory_content_hash
from khoj.database.models import Agent, KhojUser, MemoryWriteEvent, UserMemory
from khoj.utils import state

from .extraction import ExtractionFailure, canonical_fact


async def prepare_embedding(raw):
    model = await aget_default_search_model()
    provider = (state.embeddings_model or {}).get(model.name)
    if provider is None:
        raise RuntimeError("embedding_unconfigured")
    vector = list(await sync_to_async(provider.embed_query)(raw))
    if not vector or any(not math.isfinite(float(v)) for v in vector):
        raise RuntimeError("invalid_embedding")
    return model, vector


async def update_memory_in_place(*, user, memory_id, raw):
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 16000:
        raise ValueError("invalid_memory_content")
    original = await UserMemory.objects.filter(pk=memory_id, user_id=user.pk).afirst()
    if original is None:
        raise PermissionError("memory_not_found")
    if not await ConversationAdapters.ais_memory_enabled(user):
        raise PermissionError("memory_disabled")
    model, vector = await prepare_embedding(raw)
    return await sync_to_async(_update_in_place, thread_sensitive=True)(
        user, original.pk, original.updated_at, raw, model, vector
    )


@transaction.atomic
def _update_in_place(user, pk, revision, raw, model, vector):
    KhojUser.objects.select_for_update().get(pk=user.pk)
    if not ConversationAdapters.is_memory_enabled(user):
        raise PermissionError("memory_disabled")
    memory = UserMemory.objects.select_for_update().filter(pk=pk, user_id=user.pk).first()
    if memory is None:
        raise PermissionError("memory_not_found")
    if memory.updated_at != revision:
        raise ValueError("concurrent_memory_update")
    memory.raw = raw
    memory.embeddings = vector
    memory.search_model = model
    memory.content_hash = memory_content_hash(raw)
    memory.index_version += 1
    # Existing links and source metadata are preserved, not deleted/recreated.
    memory.full_clean(exclude=["embeddings"])
    memory.save(update_fields=["raw", "embeddings", "search_model", "content_hash", "index_version", "updated_at"])
    return memory


def _property(text):
    """Only locally recognized same-property corrections may supersede a fact."""
    text = canonical_fact(text)
    if re.fullmatch(r"(?:我|我的)(?:目前|当前|现在)?预算(?:已经)?(?:调整为|改为|为|是)?\d+(?:元|块|万元)", text):
        return "personal_budget"
    allergy = re.fullmatch(r"我(?:目前|当前|现在)?(?:不再)?对(花生|坚果|牛奶)(?:不)?过敏", text)
    if allergy:
        return "allergy:" + allergy.group(1)
    # Restricted demonstrable RAG migration, not a general semantic classifier.
    if re.fullmatch(
        r"我(?:目前|当前|现在)?(?:使用|不再使用|已经升级为)(?:旧版|旧的|旧|混合)rag(?:检索方案|检索|方案)?", text
    ):
        return "personal_rag"
    return None


def _explicit_correction(evidence):
    return bool(
        re.search(r"已经调整|调整为|改为|更正|不再|已经升级|\b(?:changed|corrected|no longer)\b", evidence, re.I)
    )


def apply_verified_facts(event, batch, prepared):
    """Called inside the fenced event transaction; no network/embedding here.

    Default-agent writes are exact default scope, even though default reads can
    see all of this user's agents. No proposal can name an arbitrary target ID.
    """
    scope, agent = MemoryTopicAdapters._scope(event.user, event.agent)
    if scope != event.scope_key:
        raise ExtractionFailure("source_agent_scope_changed")
    agent_scope = Q(agent_id=agent.pk) if agent else Q(agent_id__isnull=True)
    if agent is None:
        default_id = Agent.objects.filter(name="Khoj").values_list("pk", flat=True).first()
        if default_id is not None:
            agent_scope |= Q(agent_id=default_id)
    scoped = UserMemory.objects.select_for_update().filter(agent_scope, user_id=event.user_id, status="active")
    now = timezone.now()
    scoped = scoped.filter(
        Q(valid_from__isnull=True) | Q(valid_from__lte=now),
        Q(valid_to__isnull=True) | Q(valid_to__gt=now),
        Q(expires_at__isnull=True) | Q(expires_at__gt=now),
    )
    candidates = list(scoped.order_by("-updated_at", "pk")[:200])
    # A bounded candidate set is the only permitted source of update targets.
    created = 0
    pending = 0
    now = timezone.now()
    for fact, (model, vector) in zip(batch.facts, prepared, strict=True):
        if fact.valid_to and fact.valid_to <= now or fact.expires_at and fact.expires_at <= now:
            continue
        if fact.operation_hint == "retract":
            pending += 1
            continue
        if scoped.filter(Q(raw=fact.fact) | Q(content_hash=memory_content_hash(fact.fact))).exists():
            continue
        normalized = canonical_fact(fact.fact)
        active = [
            m
            for m in candidates
            if (m.valid_to is None or m.valid_to > now) and (m.expires_at is None or m.expires_at > now)
        ]
        if any(canonical_fact(m.raw) == normalized or m.content_hash == memory_content_hash(fact.fact) for m in active):
            continue
        key = _property(fact.fact)
        if fact.operation_hint == "correct" and key is None:
            pending += 1
            continue
        matches = [m for m in active if key and _property(m.raw) == key]
        if matches and (
            key.startswith("allergy:") or len(matches) != 1 or not _explicit_correction(fact.evidence_text)
        ):
            pending += 1
            continue
        previous = matches[0] if matches else None
        if previous is not None:
            source_event = (
                MemoryWriteEvent.objects.filter(
                    user_id=event.user_id,
                    conversation_id=previous.source_conversation_id,
                    turn_id=previous.source_turn_id,
                )
                .order_by("-pk")
                .first()
            )
            newer_source = source_event is not None and source_event.pk > event.pk
            newer_manual_edit = previous.updated_at > event.created_at and (
                source_event is None or previous.updated_at > source_event.updated_at
            )
            if newer_source or newer_manual_edit:
                pending += 1
                continue
        new = UserMemory(
            user_id=event.user_id,
            agent=agent,
            raw=fact.fact,
            embeddings=vector,
            search_model=model,
            memory_type=fact.memory_type,
            confidence=fact.confidence,
            valid_from=fact.valid_from,
            valid_to=fact.valid_to,
            expires_at=fact.expires_at,
            source_conversation_id=event.conversation_id,
            source_turn_id=event.turn_id,
            supersedes=previous,
            content_hash=memory_content_hash(fact.fact),
            index_version=1,
        )
        new.full_clean(exclude=["embeddings"])
        new.save()
        if previous:
            previous.status = "superseded"
            previous.valid_to = now
            previous.save(update_fields=["status", "valid_to", "updated_at"])
            candidates.remove(previous)
        topics = [MemoryTopicAdapters.ensure_topic_path(event.user, p, agent) for p in fact.topic_paths]
        if topics:
            MemoryTopicAdapters.link_memory_topics(event.user, new.pk, [t.pk for t in topics], agent)
        candidates.append(new)
        created += 1
    return created, pending
