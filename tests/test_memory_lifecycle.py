"""Verified facts update an exact user/agent scope transactionally."""

from asgiref.sync import async_to_sync

from khoj.database.models import MemoryWriteEvent, UserMemory
from khoj.processor.memory import write_events
from khoj.processor.memory.extraction import FactBatch
from tests.test_memory_extraction import fact
from tests.test_memory_retrieval import memory
from tests.test_memory_retrieval import world as world_fixture
from tests.test_memory_write_events import save

world = world_fixture


def run(w, monkeypatch, proposal=None):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(
        write_events,
        "extract_event_facts",
        AsyncMock(return_value=FactBatch.model_validate({"facts": [proposal or fact()]})),
    )
    async_to_sync(write_events.process_pending_events)()


def test_new_fact_topics_source_and_replay(world, monkeypatch):
    conversation = save(world)
    run(world, monkeypatch)
    event = MemoryWriteEvent.objects.get()
    assert event.status == "succeeded"
    m = UserMemory.objects.get()
    assert m.raw == "我对花生过敏。" and m.source_turn_id == "turn-1"
    assert m.source_conversation_id == conversation.pk and m.content_hash
    assert m.topic_links.count() == 1
    async_to_sync(write_events.process_pending_events)()
    assert UserMemory.objects.count() == 1


def test_duplicate_never_creates_second_fact(world, monkeypatch):
    memory(world, raw="我对花生过敏。", memory_type="constraint")
    save(world)
    run(world, monkeypatch)
    assert UserMemory.objects.count() == 1


def test_other_user_memory_is_untouched(world, monkeypatch):
    foreign = memory(world, user=world.other, raw="我对花生过敏。")
    save(world)
    run(world, monkeypatch)
    assert UserMemory.objects.count() == 2
    foreign.refresh_from_db()
    assert foreign.status == "active"


def _save_text(w, text, turn, conversation=None, agent=None):
    from khoj.database.models import Conversation
    from tests.test_memory_write_events import messages

    if conversation is None:
        conversation = Conversation.objects.create(user=w.u, agent=agent)
    return write_events.persist_turn(user=w.u, new_messages=messages(turn, text), conversation_id=str(conversation.pk))


def test_explicit_budget_correction_supersedes_with_source(world, monkeypatch):
    old = memory(world, raw="我的预算为3000元。", memory_type="constraint")
    _save_text(world, "我的预算已经调整为5000元。", "new")
    run(
        world,
        monkeypatch,
        fact(
            fact="我的预算已经调整为5000元。",
            evidence_text="我的预算已经调整为5000元。",
            source_turn_id="new",
            operation_hint="correct",
        ),
    )
    old.refresh_from_db()
    new = UserMemory.objects.exclude(pk=old.pk).get()
    assert old.status == "superseded" and old.valid_to
    assert new.supersedes_id == old.pk and new.source_turn_id == "new"


def test_conflicting_budget_without_clear_correction_is_pending(world, monkeypatch):
    old = memory(world, raw="我的预算为3000元。", memory_type="constraint")
    _save_text(world, "我的预算为5000元。", "new")
    run(world, monkeypatch, fact(fact="我的预算为5000元。", evidence_text="我的预算为5000元。", source_turn_id="new"))
    assert UserMemory.objects.count() == 1
    event = MemoryWriteEvent.objects.get()
    assert event.status == "skipped" and event.proposals
    old.refresh_from_db()
    assert old.status == "active"


def test_other_agent_budget_is_never_superseded(world, monkeypatch):
    foreign = memory(world, agent=world.b, raw="我的预算为3000元。")
    _save_text(world, "我的预算已经调整为5000元。", "new", agent=world.a)
    run(
        world,
        monkeypatch,
        fact(
            fact="我的预算已经调整为5000元。",
            evidence_text="我的预算已经调整为5000元。",
            source_turn_id="new",
            operation_hint="correct",
        ),
    )
    foreign.refresh_from_db()
    assert foreign.status == "active"
    assert UserMemory.objects.exclude(pk=foreign.pk).get().agent_id == world.a.pk


def test_topic_failure_rolls_back_all_facts(world, monkeypatch):
    from khoj.database.adapters.memory import MemoryTopicAdapters

    save(world)
    monkeypatch.setattr(
        MemoryTopicAdapters, "link_memory_topics", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("topic failure"))
    )
    run(world, monkeypatch)
    assert not UserMemory.objects.exists()
    assert MemoryWriteEvent.objects.get().status == "retryable"


def test_negative_rag_correction_never_leaves_positive_current(world, monkeypatch):
    old = memory(world, raw="我使用旧RAG检索方案。", memory_type="active_task")
    text = "我不再使用旧RAG检索方案。"
    _save_text(world, text, "negative")
    run(
        world,
        monkeypatch,
        fact(
            fact=text,
            evidence_text=text,
            memory_type="active_task",
            source_turn_id="negative",
            operation_hint="correct",
        ),
    )
    old.refresh_from_db()
    assert old.status == "superseded"
    assert UserMemory.objects.get(status="active").raw == text


def test_conservative_near_duplicate(world, monkeypatch):
    memory(world, raw="我正在开发 Khoj 的记忆功能。")
    text = "我正在开发 Khoj Memory 系统。"
    _save_text(world, text, "near")
    run(world, monkeypatch, fact(fact=text, evidence_text=text, source_turn_id="near", memory_type="active_task"))
    assert UserMemory.objects.count() == 1


def test_unrecognized_correction_is_pending_not_second_active_fact(world, monkeypatch):
    old = memory(world, raw="我对花生过敏。", memory_type="constraint")
    text = "我对花生不过敏。"
    _save_text(world, text, "health")
    run(world, monkeypatch, fact(fact=text, evidence_text=text, source_turn_id="health", operation_hint="correct"))
    assert UserMemory.objects.count() == 1
    assert MemoryWriteEvent.objects.get().last_error_code == "conflict_pending_confirmation"
    old.refresh_from_db()
    assert old.status == "active"


def test_old_event_cannot_override_newer_source_correction(world, monkeypatch):
    from datetime import timedelta

    from django.utils import timezone

    first = "我的预算已经调整为3000元。"
    second = "我的预算已经调整为5000元。"
    conversation = _save_text(world, first, "older")
    _save_text(world, second, "newer", conversation=conversation)
    MemoryWriteEvent.objects.filter(turn_id="older").update(next_retry_at=timezone.now() + timedelta(days=1))
    run(world, monkeypatch, fact(fact=second, evidence_text=second, source_turn_id="newer", operation_hint="correct"))
    MemoryWriteEvent.objects.filter(turn_id="older").update(next_retry_at=timezone.now() - timedelta(seconds=1))
    run(world, monkeypatch, fact(fact=first, evidence_text=first, source_turn_id="older", operation_hint="correct"))
    current = UserMemory.objects.get(status="active")
    assert current.raw == second
    assert MemoryWriteEvent.objects.get(turn_id="older").last_error_code == "conflict_pending_confirmation"


def test_exact_duplicate_older_than_candidate_window_is_not_reinserted(world, monkeypatch):
    original = memory(world, raw="我对花生过敏。")
    UserMemory.objects.bulk_create(
        [
            UserMemory(user=world.u, raw=f"我喜欢颜色{i}。", embeddings=[1, 0, 0], search_model=world.search)
            for i in range(201)
        ]
    )
    save(world)
    run(world, monkeypatch)
    assert UserMemory.objects.filter(raw=original.raw).count() == 1


def test_retraction_is_pending_even_for_exact_candidate(world, monkeypatch):
    memory(world, raw="我对花生过敏。")
    save(world)
    run(world, monkeypatch, fact(operation_hint="retract"))
    assert UserMemory.objects.count() == 1
    assert MemoryWriteEvent.objects.get().last_error_code == "conflict_pending_confirmation"


def test_allergy_negation_is_pending_even_if_model_calls_it_create(world, monkeypatch):
    old = memory(world, raw="我对花生过敏。", memory_type="constraint")
    text = "我对花生不过敏。"
    _save_text(world, text, "health-create")
    run(
        world, monkeypatch, fact(fact=text, evidence_text=text, source_turn_id="health-create", operation_hint="create")
    )
    assert UserMemory.objects.count() == 1
    assert MemoryWriteEvent.objects.get().last_error_code == "conflict_pending_confirmation"
    old.refresh_from_db()
    assert old.status == "active"


def test_default_writer_recognizes_persisted_default_agent_identity(world, monkeypatch):
    memory(world, agent=world.default, raw="我对花生过敏。", memory_type="constraint")
    save(world)
    run(world, monkeypatch)
    assert UserMemory.objects.count() == 1


def test_explicit_expired_validity_does_not_create_current_memory(world, monkeypatch):
    from datetime import datetime, timezone

    text = "我的预算为3000元，有效至2025-01-01T00:00:00+00:00。"
    _save_text(world, text, "expired")
    run(
        world,
        monkeypatch,
        fact(
            fact=text,
            evidence_text=text,
            source_turn_id="expired",
            expires_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        ),
    )
    assert not UserMemory.objects.exists()
    assert MemoryWriteEvent.objects.get().status == "succeeded"


def test_multiple_atomic_facts_commit_with_same_verified_turn(world, monkeypatch):
    from unittest.mock import AsyncMock

    from khoj.database.models import MemoryTopicLink

    text = "我对花生过敏。我喜欢蓝色。"
    _save_text(world, text, "multi")
    batch = FactBatch.model_validate(
        {
            "facts": [
                fact(source_turn_id="multi"),
                fact(
                    fact="我喜欢蓝色。",
                    evidence_text="我喜欢蓝色。",
                    source_turn_id="multi",
                    memory_type="core_profile",
                    topic_paths=["资料"],
                ),
            ]
        }
    )
    monkeypatch.setattr(write_events, "extract_event_facts", AsyncMock(return_value=batch))
    async_to_sync(write_events.process_pending_events)()
    assert UserMemory.objects.filter(source_turn_id="multi").count() == 2
    assert MemoryTopicLink.objects.count() == 2
    assert MemoryWriteEvent.objects.get().status == "succeeded"


def test_explicit_hybrid_rag_upgrade_supersedes_legacy_rag(world, monkeypatch):
    old = memory(world, raw="我目前使用旧版 RAG。", memory_type="active_task")
    text = "我已经升级为混合 RAG。"
    _save_text(world, text, "rag-upgrade")
    run(
        world,
        monkeypatch,
        fact(
            fact=text,
            evidence_text=text,
            source_turn_id="rag-upgrade",
            memory_type="active_task",
            operation_hint="correct",
        ),
    )
    old.refresh_from_db()
    assert old.status == "superseded"
    current = UserMemory.objects.get(status="active")
    assert current.raw == text and current.supersedes_id == old.pk
    assert current.source_turn_id == "rag-upgrade"
