"""Durable atomic save/outbox and finite, fenced processing."""

from datetime import timedelta
from unittest.mock import AsyncMock

import pytest
from asgiref.sync import async_to_sync
from django.utils import timezone

from khoj.database.adapters import ConversationAdapters
from khoj.database.models import ChatMessageModel, MemoryWriteEvent, UserMemory
from khoj.processor.memory import write_events
from tests.test_memory_retrieval import world as world_fixture

world = world_fixture


def messages(turn="turn-1", text="我对花生过敏。", answer="记住了。"):
    return [
        ChatMessageModel(by="you", message=text, turnId=turn),
        ChatMessageModel(by="khoj", message=answer, turnId=turn),
    ]


def save(w, **kwargs):
    return write_events.persist_turn(user=w.u, new_messages=messages(), **kwargs)


def test_save_and_event_atomic(world):
    conversation = save(world)
    event = MemoryWriteEvent.objects.get(conversation=conversation)
    assert event.turn_id == "turn-1" and event.status == "pending"
    assert len(conversation.messages) == 2
    save(world, conversation_id=str(conversation.pk))
    assert MemoryWriteEvent.objects.count() == 1
    conversation.refresh_from_db()
    assert len(conversation.messages) == 2


def test_event_failure_rolls_back_conversation(world, monkeypatch):
    from khoj.database.models import Conversation

    monkeypatch.setattr(
        MemoryWriteEvent.objects, "get_or_create", lambda **k: (_ for _ in ()).throw(RuntimeError("fail"))
    )
    with pytest.raises(RuntimeError):
        save(world)
    assert not Conversation.objects.filter(user=world.u).exists()


@pytest.mark.parametrize("mode", ["disabled", "empty", "interrupted", "automation"])
def test_ineligible_turn_never_creates_event(world, monkeypatch, mode):
    if mode == "disabled":
        monkeypatch.setattr(ConversationAdapters, "is_memory_enabled", lambda user: False)
    kwargs = {}
    if mode in ("empty", "interrupted"):
        kwargs["completed"] = False
    if mode == "automation":
        kwargs["automation_id"] = "job"
    save(world, **kwargs)
    assert MemoryWriteEvent.objects.count() == 0


def test_claim_is_exclusive_and_expired_lease_recovers(world):
    save(world)
    first = write_events.claim_event()
    assert first is not None
    assert write_events.claim_event() is None
    MemoryWriteEvent.objects.filter(pk=first.pk).update(lease_until=timezone.now() - timedelta(seconds=1))
    second = write_events.claim_event()
    assert second.pk == first.pk and second.lease_token != first.lease_token
    assert second.attempt_count == 2


def test_disabled_replay_never_calls_cloud(world, monkeypatch):
    save(world)
    monkeypatch.setattr(ConversationAdapters, "is_memory_enabled", lambda user: False)

    async def forbidden(**k):
        raise AssertionError("disabled cloud extraction")

    monkeypatch.setattr(write_events, "extract_event_facts", forbidden)
    async_to_sync(write_events.process_pending_events)()
    assert MemoryWriteEvent.objects.get().status == "skipped"
    assert not UserMemory.objects.exists()


def test_bad_json_fails_without_mutation(world, monkeypatch):
    from khoj.processor.memory.extraction import ExtractionFailure

    save(world)
    monkeypatch.setattr(write_events, "extract_event_facts", AsyncMock(side_effect=ExtractionFailure("invalid_json")))
    async_to_sync(write_events.process_pending_events)()
    event = MemoryWriteEvent.objects.get()
    assert event.status == "failed" and event.last_error_code == "invalid_json"
    assert not UserMemory.objects.exists()


def test_finite_retries(world, monkeypatch):
    save(world)
    monkeypatch.setattr(write_events, "extract_event_facts", AsyncMock(side_effect=TimeoutError()))
    for _ in range(3):
        async_to_sync(write_events.process_pending_events)()
        MemoryWriteEvent.objects.update(next_retry_at=timezone.now() - timedelta(seconds=1))
    event = MemoryWriteEvent.objects.get()
    assert event.status == "failed" and event.attempt_count == 3


def test_stale_lease_cannot_finish_after_reclaim(world):
    from khoj.processor.memory.extraction import FactBatch

    save(world)
    first = write_events.claim_event()
    MemoryWriteEvent.objects.filter(pk=first.pk).update(lease_until=timezone.now() - timedelta(seconds=1))
    second = write_events.claim_event()
    write_events._finish(first, batch=FactBatch(facts=[]))
    event = MemoryWriteEvent.objects.get()
    assert event.status == "processing" and event.lease_token == second.lease_token
    assert not UserMemory.objects.exists()


def test_source_mutation_fails_without_extraction(world, monkeypatch):
    conversation = save(world)
    conversation.conversation_log["chat"][0]["message"] = "edited source"
    conversation.save()
    model = AsyncMock()
    monkeypatch.setattr(write_events, "extract_event_facts", model)
    async_to_sync(write_events.process_pending_events)()
    assert MemoryWriteEvent.objects.get().status == "failed"
    model.assert_not_awaited()


def test_disabling_during_extraction_prevents_write(world, monkeypatch):
    from khoj.processor.memory.extraction import FactBatch
    from tests.test_memory_extraction import fact

    save(world)

    async def extract(**kwargs):
        monkeypatch.setattr(ConversationAdapters, "is_memory_enabled", lambda user: False)
        return FactBatch.model_validate({"facts": [fact()]})

    monkeypatch.setattr(write_events, "extract_event_facts", extract)
    async_to_sync(write_events.process_pending_events)()
    assert not UserMemory.objects.exists()
    assert MemoryWriteEvent.objects.get().status == "skipped"
    assert world.calls == []


def test_save_to_log_then_event_then_topic_read(world, monkeypatch):
    from khoj.processor.conversation.utils import save_to_conversation_log
    from khoj.processor.memory.config import MemoryConfig
    from khoj.processor.memory.extraction import FactBatch
    from khoj.processor.memory.service import MemoryService
    from tests.test_memory_extraction import fact

    async_to_sync(save_to_conversation_log)("我对花生过敏。", "记住了。", world.u, tracer={"mid": "turn-1"})
    assert MemoryWriteEvent.objects.count() == 1
    monkeypatch.setattr(
        write_events, "extract_event_facts", AsyncMock(return_value=FactBatch.model_validate({"facts": [fact()]}))
    )
    async_to_sync(write_events.process_pending_events)()
    context = async_to_sync(MemoryService(MemoryConfig(analyzer_mode="rules")).retrieve_context)(
        user=world.u, agent=None, query="早餐过敏", chat_history=[]
    )
    assert "我对花生过敏。" in context.rendered_text


def test_recovery_command_initializes_embedding_runtime(monkeypatch):
    from django.core.management import call_command

    from khoj import configure
    from khoj.database.management.commands import process_memory_events

    calls = []
    monkeypatch.setattr(configure, "initialize_server", lambda **kwargs: calls.append("initialize"))

    async def process(**kwargs):
        calls.append("process")
        return 0

    monkeypatch.setattr(process_memory_events, "process_pending_events", process)
    call_command("process_memory_events", limit=1)
    assert calls == ["initialize", "process"]


@pytest.mark.django_db(transaction=True)
def test_concurrent_claims_only_one_worker_gets_turn(world):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections

    save(world)
    barrier = Barrier(2)

    def claim():
        close_old_connections()
        try:
            barrier.wait(timeout=5)
            event = write_events.claim_event()
            return event.pk if event else None
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim(), range(2)))
    assert sum(result is not None for result in results) == 1
    assert MemoryWriteEvent.objects.get().attempt_count == 1


def test_revoked_agent_scope_never_sends_source_to_cloud(world, monkeypatch):
    from khoj.database.models import Conversation

    conversation = Conversation.objects.create(user=world.u, agent=world.a)
    save(world, conversation_id=str(conversation.pk))
    world.a.creator = world.other
    world.a.save()
    calls = AsyncMock()
    monkeypatch.setattr(write_events, "extract_event_facts", calls)
    async_to_sync(write_events.process_pending_events)()
    calls.assert_not_awaited()
    assert not UserMemory.objects.exists()


def test_completed_turn_saved_while_disabled_is_not_retroactively_enqueued(world, monkeypatch):
    original = ConversationAdapters.is_memory_enabled
    monkeypatch.setattr(ConversationAdapters, "is_memory_enabled", lambda user: False)
    conversation = save(world)
    assert not MemoryWriteEvent.objects.exists()
    monkeypatch.setattr(ConversationAdapters, "is_memory_enabled", original)
    save(world, conversation_id=str(conversation.pk))
    assert not MemoryWriteEvent.objects.exists()


def test_changed_conversation_agent_fails_before_cloud(world, monkeypatch):
    from khoj.database.models import Conversation

    conversation = Conversation.objects.create(user=world.u, agent=world.a)
    save(world, conversation_id=str(conversation.pk))
    conversation.refresh_from_db()
    conversation.agent = world.b
    conversation.save()
    calls = AsyncMock()
    monkeypatch.setattr(write_events, "extract_event_facts", calls)
    async_to_sync(write_events.process_pending_events)()
    calls.assert_not_awaited()
    assert MemoryWriteEvent.objects.get().status == "failed"
    assert not UserMemory.objects.exists()


def test_scheduler_marks_even_unprefixed_legacy_jobs_as_automated(world, monkeypatch):
    from types import SimpleNamespace

    from khoj.routers import helpers
    from khoj.utils import state

    sent = []
    monkeypatch.setattr(state, "anonymous_mode", True)

    def post(url, **kwargs):
        sent.append(kwargs["json"])
        return SimpleNamespace(status_code=500, text="mock transport stop")

    monkeypatch.setattr(helpers.requests, "post", post)
    helpers.scheduled_chat("我正在开发Khoj记忆系统。", "request", "subject", world.u, "http://localhost/api/chat")
    assert sent[0]["q"].startswith("/automated_task ")
