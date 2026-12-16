"""Transactional conversation outbox with recoverable leases and fenced effects."""

import hashlib
import json
import logging
import uuid
from datetime import timedelta

from asgiref.sync import async_to_sync, sync_to_async
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from khoj.database.adapters import ConversationAdapters
from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import Conversation, KhojUser, MemoryWriteEvent
from khoj.database.models.memory import memory_agent_scope
from khoj.utils.helpers import clean_object_for_db

from .extraction import ExtractionFailure, extract_event_facts, validate_source_facts
from .lifecycle import apply_verified_facts, prepare_embedding

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 3
LEASE_SECONDS = 180


def _turn_data(messages, turn_id):
    turns = [m for m in messages if m.turnId == turn_id]
    users = [m for m in turns if m.by == "you"]
    assistants = [m for m in turns if m.by == "khoj"]
    if (
        len(users) != 1
        or len(assistants) != 1
        or not isinstance(users[0].message, str)
        or not isinstance(assistants[0].message, str)
        or not users[0].message.strip()
        or not assistants[0].message.strip()
    ):
        raise ExtractionFailure("incomplete_turn")
    if users[0].automationId or assistants[0].automationId:
        raise ExtractionFailure("automation_turn")
    text = users[0].message
    if len(text) > 16000:
        raise ExtractionFailure("oversized_source_turn")
    digest = hashlib.sha256(json.dumps([text, assistants[0].message], ensure_ascii=False).encode()).hexdigest()
    return text, digest


@transaction.atomic
def persist_turn(
    *,
    user,
    new_messages,
    client_application=None,
    conversation_id=None,
    user_message=None,
    completed=True,
    automation_id=None,
):
    """One transaction saves the turn AND its durable event, or neither.

    User row lock serializes duplicate new-turn deliveries and scoped writes.
    Existing conversation id must match ownership/client rather than falling
    through and creating an unrelated conversation.
    """
    KhojUser.objects.select_for_update().get(pk=user.pk)
    rows = Conversation.objects.select_for_update().filter(user_id=user.pk, client=client_application)
    if conversation_id:
        conversation = rows.filter(pk=conversation_id).first()
        if conversation is None:
            raise PermissionError("conversation_not_found")
    else:
        conversation = rows.order_by("-updated_at").first()
    if conversation is None:
        conversation = Conversation.objects.create(user=user, client=client_application)
    messages = conversation.messages
    turn_id = new_messages[0].turnId if new_messages else None
    if turn_id and len(turn_id) > 200:
        raise ValueError("invalid_turn_id")
    existing = [m for m in messages if turn_id and m.turnId == turn_id]
    if existing:
        # A completed replay must be identical; partial saves may be upgraded.
        if any(m.by == "khoj" and m.message for m in existing):
            if [(m.by, m.message) for m in existing] != [(m.by, m.message) for m in new_messages]:
                if not completed:
                    return conversation
                raise ValueError("conflicting_turn_replay")
            # A completed turn is immutable/idempotent. In particular a turn
            # originally saved with memory disabled must not acquire an auto
            # event merely because settings changed before a duplicate request.
            return conversation
        else:
            messages = [m for m in messages if m.turnId != turn_id] + new_messages
    else:
        messages += new_messages
    conversation.conversation_log = clean_object_for_db({"chat": [m.model_dump() for m in messages]})
    conversation.slug = user_message.strip()[:200] if user_message else conversation.slug
    conversation.save(update_fields=["conversation_log", "slug", "updated_at"])
    if completed and not automation_id and turn_id and ConversationAdapters.is_memory_enabled(user):
        try:
            _, digest = _turn_data(new_messages, turn_id)
        except ExtractionFailure:
            return conversation
        scope, agent = memory_agent_scope(conversation.agent_id)
        MemoryWriteEvent.objects.get_or_create(
            user=user,
            conversation=conversation,
            turn_id=turn_id,
            event_type="extract_facts",
            defaults={"agent": agent, "scope_key": scope, "source_digest": digest},
        )
    return conversation


@transaction.atomic
def claim_event():
    now = timezone.now()
    MemoryWriteEvent.objects.filter(status="processing", lease_until__lte=now, attempt_count__gte=MAX_ATTEMPTS).update(
        status="failed", last_error_code="lease_exhausted"
    )
    due = Q(status__in=["pending", "retryable"], next_retry_at__lte=now) | Q(status="processing", lease_until__lte=now)
    event = (
        MemoryWriteEvent.objects.select_for_update(skip_locked=True)
        .filter(due, attempt_count__lt=MAX_ATTEMPTS)
        .order_by("next_retry_at", "pk")
        .first()
    )
    if event is None:
        return None
    event.status = "processing"
    event.attempt_count += 1
    event.lease_token = uuid.uuid4()
    event.lease_until = now + timedelta(seconds=LEASE_SECONDS)
    event.save(update_fields=["status", "attempt_count", "lease_token", "lease_until", "updated_at"])
    return event


def _source(event):
    conversation = Conversation.objects.get(pk=event.conversation_id, user_id=event.user_id)
    text, digest = _turn_data(conversation.messages, event.turn_id)
    conversation_scope, _ = memory_agent_scope(conversation.agent_id)
    if conversation_scope != event.scope_key:
        # Mirror PR-1's source-conversation scope invariant before spending a
        # cloud call, rather than failing late during UserMemory.full_clean.
        raise ExtractionFailure("source_agent_scope_changed")
    if digest != event.source_digest:
        raise ExtractionFailure("source_changed")
    scope, _ = memory_agent_scope(event.agent_id)
    if scope != event.scope_key:
        raise ExtractionFailure("source_agent_scope_changed")
    return text


def _load_claim(event):
    current = MemoryWriteEvent.objects.select_related("user", "agent__chat_model", "conversation").get(pk=event.pk)
    if current.status != "processing" or current.lease_token != event.lease_token:
        raise ExtractionFailure("lease_lost")
    try:
        MemoryTopicAdapters._scope(current.user, current.agent)
    except PermissionDenied as error:
        raise ExtractionFailure("source_agent_access_revoked") from error
    return current, _source(current), ConversationAdapters.is_memory_enabled(current.user)


@transaction.atomic
def _finish(event, *, batch=None, prepared=(), error=None, retryable=False):
    current = MemoryWriteEvent.objects.select_for_update().select_related("user").get(pk=event.pk)
    if current.status != "processing" or current.lease_token != event.lease_token:
        return
    KhojUser.objects.select_for_update().get(pk=current.user_id)
    if not ConversationAdapters.is_memory_enabled(current.user):
        current.status = "skipped"
        current.last_error_code = "memory_disabled"
    elif error:
        current.status = "retryable" if retryable and current.attempt_count < MAX_ATTEMPTS else "failed"
        current.last_error_code = error
        current.next_retry_at = timezone.now() + timedelta(seconds=30 * 2 ** (current.attempt_count - 1))
    else:
        text = _source(current)
        validate_source_facts(batch, user_text=text, turn_id=current.turn_id)
        current.proposals = [f.model_dump(mode="json") for f in batch.facts]
        _, pending = apply_verified_facts(current, batch, prepared)
        current.status = "skipped" if pending else "succeeded"
        current.last_error_code = "conflict_pending_confirmation" if pending else ""
    current.lease_until = None
    current.save(update_fields=["status", "last_error_code", "next_retry_at", "lease_until", "proposals", "updated_at"])


async def process_pending_events(*, limit=10):
    if type(limit) is not int or not 0 < limit <= 100:
        raise ValueError("invalid_event_limit")
    count = 0
    for _ in range(limit):
        event = await sync_to_async(claim_event, thread_sensitive=True)()
        if event is None:
            break
        try:
            loaded, text, enabled = await sync_to_async(_load_claim, thread_sensitive=True)(event)
            if not enabled:
                await sync_to_async(_finish, thread_sensitive=True)(event, error="memory_disabled")
                continue
            batch = await extract_event_facts(
                user=loaded.user, agent=loaded.agent, user_text=text, turn_id=loaded.turn_id
            )
            validate_source_facts(batch, user_text=text, turn_id=loaded.turn_id)
            prepared = []
            for fact in batch.facts:
                # Recheck immediately before each further external embedding,
                # including when the user toggled memory during extraction.
                enabled = await sync_to_async(ConversationAdapters.is_memory_enabled)(loaded.user)
                if not enabled:
                    break
                prepared.append(await prepare_embedding(fact.fact))
            if not enabled:
                await sync_to_async(_finish, thread_sensitive=True)(event, error="memory_disabled")
                continue
            await sync_to_async(_finish, thread_sensitive=True)(event, batch=batch, prepared=prepared)
        except ExtractionFailure as error:
            await sync_to_async(_finish, thread_sensitive=True)(event, error=str(error))
            logger.warning("memory_write_failure=%s", str(error))
        except Exception as error:
            # Never log the provider/source response. Late remote output cannot
            # write anything; DB effects require the current event lease token.
            code = "temporary_" + type(error).__name__
            await sync_to_async(_finish, thread_sensitive=True)(event, error=code, retryable=True)
            logger.warning("memory_write_failure=%s", code)
        count += 1
    return count


def run_pending_memory_events():
    """Importable APScheduler callback and management-command recovery hook."""
    return async_to_sync(process_pending_events)()


@transaction.atomic
def enqueue_saved_turn(*, user, conversation_id, turn_id):
    """Compatibility/recovery enqueue uses persisted server records only."""
    KhojUser.objects.select_for_update().get(pk=user.pk)
    if not ConversationAdapters.is_memory_enabled(user):
        return None
    conversation = Conversation.objects.select_for_update().get(pk=conversation_id, user_id=user.pk)
    _, digest = _turn_data(conversation.messages, turn_id)
    scope, agent = memory_agent_scope(conversation.agent_id)
    event, _ = MemoryWriteEvent.objects.get_or_create(
        user=user,
        conversation=conversation,
        turn_id=turn_id,
        event_type="extract_facts",
        defaults={"agent": agent, "scope_key": scope, "source_digest": digest},
    )
    return event
