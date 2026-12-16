"""Backfill must preserve historical facts/vectors and never infer semantics."""

import hashlib
import json
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import MemoryTopic, MemoryTopicLink, ServerChatSettings, UserConversationConfig, UserMemory
from tests.helpers import ServerChatSettingsFactory, UserFactory


def run_command(*args):
    output = StringIO()
    errors = StringIO()
    call_command("backfill_memory_metadata", *args, stdout=output, stderr=errors)
    return json.loads(output.getvalue()), errors.getvalue()


@pytest.fixture
def memories():
    user = UserFactory()
    return [UserMemory.objects.create(user=user, raw=f"Original {i}", embeddings=[0.125, 0.5]) for i in range(5)]


def original_rows():
    with connection.cursor() as cursor:
        cursor.execute("""SELECT id,raw,embeddings::text,user_id,agent_id,search_model_id,created_at,updated_at
                          FROM database_usermemory ORDER BY id""")
        return cursor.fetchall()


def test_dry_run_has_no_writes(memories):
    original = original_rows()
    stats, _ = run_command("--dry-run", "--batch-size", "2", "--limit", "3")
    assert stats["total"] == stats["unclassified"] == stats["without_topics"] == 5
    assert stats["estimated"] == stats["scanned"] == stats["would_update"] == 3
    assert stats["batches"] == 2
    assert stats["updated"] == 0
    assert original_rows() == original
    assert not UserMemory.objects.filter(content_hash__isnull=False).exists()
    assert MemoryTopic.objects.count() == MemoryTopicLink.objects.count() == 0


def test_apply_preserves_rows_and_is_idempotent(memories):
    original = original_rows()
    first, _ = run_command("--apply", "--batch-size", "2")
    assert first["updated"] == 5 and first["batches"] == 3
    for memory in UserMemory.objects.all():
        assert memory.content_hash == hashlib.sha256(memory.raw.encode()).hexdigest()
        assert memory.memory_type == "unclassified" and memory.index_version == 0
        assert memory.valid_from is None and memory.source_conversation_id is None
    second, _ = run_command("--apply")
    assert second["updated"] == 0 and second["skipped"]["already_current"] == 5
    assert original_rows() == original
    assert MemoryTopic.objects.count() == MemoryTopicLink.objects.count() == 0


def test_limit_resume_and_user_filter(memories):
    other = UserMemory.objects.create(user=UserFactory(), raw="other user", embeddings=[0.1])
    first, _ = run_command("--apply", "--batch-size", "2", "--limit", "3", "--user-id", str(memories[0].user_id))
    assert first["updated"] == 3
    second, _ = run_command(
        "--apply", "--resume-after-id", str(first["last_id"]), "--user-id", str(memories[0].user_id)
    )
    assert second["updated"] == 2
    other.refresh_from_db()
    assert other.content_hash is None


def test_disabled_user_and_server_skipped(memories):
    UserConversationConfig.objects.create(user_id=memories[0].user_id, enable_memory=False)
    stats, _ = run_command("--apply")
    assert stats["skipped"]["memory_disabled"] == 5 and stats["updated"] == 0
    assert not UserMemory.objects.filter(content_hash__isnull=False).exists()
    UserConversationConfig.objects.all().delete()
    ServerChatSettingsFactory(memory_mode=ServerChatSettings.MemoryMode.DISABLED)
    stats, _ = run_command("--apply")
    assert stats["skipped"]["memory_disabled"] == 5


def test_failure_recovery_is_per_row(memories, monkeypatch):
    from khoj.database.management.commands import backfill_memory_metadata as module

    actual = module.memory_content_hash

    def fail(raw):
        if raw == "Original 2":
            raise RuntimeError("Injected failure")
        return actual(raw)

    monkeypatch.setattr(module, "memory_content_hash", fail)
    stats, errors = run_command("--apply", "--batch-size", "3")
    assert stats["updated"] == 4 and stats["errors"] == 1
    assert "Original 2" not in errors
    assert UserMemory.objects.get(pk=memories[2].pk).content_hash is None
    monkeypatch.setattr(module, "memory_content_hash", actual)
    stats, _ = run_command("--apply")
    assert stats["updated"] == 1 and stats["errors"] == 0


def test_existing_topics_are_not_duplicated(memories):
    memory = memories[0]
    topic = MemoryTopicAdapters.ensure_topic_path(memory.user, "Explicit/Topic")
    MemoryTopicLink.objects.create(memory=memory, topic=topic)
    run_command("--apply")
    run_command("--apply")
    memory.refresh_from_db()
    assert memory.index_version == 1
    assert MemoryTopicLink.objects.count() == 1 and MemoryTopic.objects.count() == 2


@pytest.mark.parametrize(
    "args", [("--batch-size", "0"), ("--limit", "-1"), ("--resume-after-id", "-1"), ("--apply", "--dry-run")]
)
def test_invalid_command_args(args):
    with pytest.raises((CommandError, SystemExit)):
        run_command(*args)
