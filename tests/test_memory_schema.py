"""Additive memory metadata, legacy compatibility and historical-row preservation."""

from unittest.mock import Mock

import pytest
from asgiref.sync import async_to_sync
from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from khoj.database.adapters import UserMemoryAdapters, get_default_search_model
from khoj.database.models import Agent, MemoryTopic, MemoryTopicLink, UserMemory
from khoj.utils import state
from tests.helpers import ChatModelFactory, UserFactory


def test_safe_defaults_and_nullable_metadata():
    memory = UserMemory.objects.create(user=UserFactory(), raw="legacy fact", embeddings=[0.1, 0.2])
    memory.refresh_from_db()
    assert memory.memory_type == UserMemory.MemoryType.UNCLASSIFIED
    assert memory.status == UserMemory.Status.ACTIVE
    assert memory.index_version == 0
    for field in (
        "importance",
        "confidence",
        "valid_from",
        "valid_to",
        "expires_at",
        "source_conversation",
        "source_turn_id",
        "supersedes",
        "content_hash",
    ):
        assert getattr(memory, field) is None
    assert memory.raw == "legacy fact"
    assert memory._meta.pk.get_internal_type() == "BigAutoField"


@pytest.mark.parametrize(
    "field,value",
    [
        ("memory_type", "working_memory"),
        ("status", "invalid"),
        ("importance", -1),
        ("confidence", 1.1),
        ("index_version", -1),
    ],
)
def test_metadata_validation(field, value):
    memory = UserMemory(user=UserFactory(), raw="fact", embeddings=[0.1], **{field: value})
    with pytest.raises(ValidationError):
        memory.full_clean()


def test_legacy_save_keeps_embedding_and_agent_behavior(monkeypatch):
    user = UserFactory()
    chat_model = ChatModelFactory()
    default = Agent.objects.create(name="Khoj", chat_model=chat_model)
    custom = Agent.objects.create(name="Custom", chat_model=chat_model, creator=user)
    model = get_default_search_model()
    encoder = Mock()
    encoder.embed_query.return_value = [0.25, 0.5]
    monkeypatch.setattr(state, "embeddings_model", {model.name: encoder})

    async def save(agent):
        return await UserMemoryAdapters.save_memory(user=user, memory="unchanged", agent=agent)

    one = async_to_sync(save)(default)
    two = async_to_sync(save)(custom)
    assert one.agent_id is None and two.agent_id == custom.pk
    assert one.memory_type == "unclassified" and one.index_version == 0
    assert one.raw == two.raw == "unchanged"
    assert one.search_model_id == model.pk
    assert list(one.embeddings) == [0.25, 0.5]
    assert encoder.embed_query.call_count == 2


@pytest.mark.django_db(transaction=True)
def test_additive_migration_preserves_historical_memory():
    assert str(connection.settings_dict["NAME"]).startswith("test_"), "Migration rollback only in test DB"
    before = [("database", "0100_add_deepseek_chat_model_type")]
    after = [("database", "0101_memory_topic_metadata")]
    executor = MigrationExecutor(connection)
    try:
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        user = apps.get_model("database", "KhojUser").objects.create(username="historical-memory-user")
        search = apps.get_model("database", "SearchModelConfig").objects.create(name="historical-search")
        memory = apps.get_model("database", "UserMemory").objects.create(
            user_id=user.pk,
            raw="Historical content preserved exactly",
            embeddings=[0.125, 0.5],
            search_model_id=search.pk,
        )
        query = """SELECT id, raw, embeddings::text, user_id, agent_id, search_model_id, created_at, updated_at
                   FROM database_usermemory WHERE id = %s"""
        with connection.cursor() as cursor:
            cursor.execute(query, [memory.pk])
            original = cursor.fetchone()
        MigrationExecutor(connection).migrate(after)
        with connection.cursor() as cursor:
            cursor.execute(query, [memory.pk])
            assert cursor.fetchone() == original
        memory = UserMemory.objects.get(pk=memory.pk)
        assert memory.memory_type == "unclassified" and memory.status == "active"
        assert memory.content_hash is None and memory.index_version == 0
        topic = MemoryTopic.objects.create(user_id=user.pk, name="Migrated")
        MemoryTopicLink.objects.create(memory=memory, topic=topic, tag_source="explicit")
        assert MemoryTopicLink.objects.filter(memory=memory).count() == 1
    finally:
        MigrationExecutor(connection).migrate(after)


def test_legacy_reads_do_not_filter_new_metadata(monkeypatch):
    from datetime import timedelta

    from django.utils import timezone

    user = UserFactory()
    model = get_default_search_model()
    encoder = Mock()
    encoder.embed_query.return_value = [1.0, 0.0]
    monkeypatch.setattr(state, "embeddings_model", {model.name: encoder})
    memory = UserMemory.objects.create(
        user=user,
        raw="Still visible to legacy",
        embeddings=[1.0, 0.0],
        status=UserMemory.Status.RETRACTED,
        expires_at=timezone.now() - timedelta(days=1),
    )

    async def retrieve():
        recent = await UserMemoryAdapters.pull_memories(user=user)
        vector = await UserMemoryAdapters.search_memories("fact", user=user)
        return [m.pk for m in recent], [m.pk for m in vector]

    recent, vector = async_to_sync(retrieve)()
    assert memory.pk in recent and memory.pk in vector
