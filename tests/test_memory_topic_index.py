"""Scoped topic paths, many-to-many links and opt-in incremental writes."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest
from asgiref.sync import async_to_sync
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, close_old_connections, transaction

from khoj.database.adapters import get_default_search_model
from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import Agent, MemoryTopic, MemoryTopicLink, UserConversationConfig, UserMemory
from khoj.utils import state
from tests.helpers import ChatModelFactory, UserFactory


@pytest.fixture
def scopes():
    user, other = UserFactory(), UserFactory()
    chat = ChatModelFactory()
    default = Agent.objects.create(name="Khoj", chat_model=chat, privacy_level=Agent.PrivacyLevel.PUBLIC)
    a = Agent.objects.create(name="Custom A", chat_model=chat, creator=user)
    b = Agent.objects.create(name="Custom B", chat_model=chat, creator=user)
    return user, other, default, a, b


def test_topic_paths_normalization_and_hierarchy(scopes):
    user, _, _, _, _ = scopes
    topic = MemoryTopicAdapters.ensure_topic_path(user, "  Ｋｈｏｊ / RAG /ＢＭ２５ ")
    assert topic.canonical_path == "khoj/rag/bm25"
    assert topic.parent.parent.parent is None
    assert MemoryTopic.objects.count() == 3
    assert MemoryTopicAdapters.ensure_topic_path(user, "khoj/rag/bm25").pk == topic.pk
    another = MemoryTopicAdapters.ensure_topic_path(user, "Khoj/Provider/BM25")
    assert another.pk != topic.pk
    assert len(MemoryTopicAdapters.get_topic_children(user, topic.parent.parent.pk)) == 2


@pytest.mark.parametrize("path", ["", " / x", "a//b", "a/b/c/d", "x/ ", "a/\x00b"])
def test_invalid_paths(scopes, path):
    with pytest.raises((ValueError, ValidationError)):
        MemoryTopicAdapters.ensure_topic_path(scopes[0], path)
    assert MemoryTopic.objects.count() == 0


def test_cross_user_agent_scope_and_read_permissions(scopes):
    user, other, default, a, b = scopes
    public = MemoryTopicAdapters.ensure_topic_path(user, "Khoj", default)
    custom = MemoryTopicAdapters.ensure_topic_path(user, "Khoj", a)
    custom_b = MemoryTopicAdapters.ensure_topic_path(user, "Khoj", b)
    foreign = MemoryTopicAdapters.ensure_topic_path(other, "Khoj")
    assert public.scope_key == "user-default" and public.agent_id is None
    assert custom.scope_key == f"agent:{a.pk}"
    assert {t.pk for t in MemoryTopicAdapters.list_topics(user, default)} == {public.pk, custom.pk, custom_b.pk}
    assert [t.pk for t in MemoryTopicAdapters.list_topics(user, a)] == [custom.pk]
    assert foreign.pk not in {t.pk for t in MemoryTopicAdapters.list_topics(user)}
    with pytest.raises(PermissionDenied):
        MemoryTopicAdapters.get_topic_children(other, custom.pk)
    with pytest.raises(PermissionDenied):
        MemoryTopicAdapters.ensure_topic_path(other, "Private", a)
    with pytest.raises(PermissionDenied):
        MemoryTopicAdapters.get_topic_children(user, custom_b.pk, a)


def test_reject_cycles_cross_scope_and_moves(scopes):
    user, other, _, a, _ = scopes
    leaf = MemoryTopicAdapters.ensure_topic_path(user, "a/b/c")
    root = leaf.parent.parent
    root.parent = leaf
    with pytest.raises(ValidationError):
        root.save()
    with pytest.raises(ValidationError):
        MemoryTopic.objects.create(user=other, name="foreign", parent=leaf.parent)
    with pytest.raises(ValidationError):
        MemoryTopic.objects.create(user=user, agent=a, name="foreign scope", parent=leaf.parent)
    with pytest.raises(ValidationError):
        MemoryTopic.objects.create(user=user, name="fourth", parent=leaf)
    leaf.name = "moved"
    with pytest.raises(ValidationError, match="immutable"):
        leaf.save()


def test_links_many_to_many_idempotence_and_deletion(scopes):
    user = scopes[0]
    m1 = UserMemory.objects.create(user=user, raw="one", embeddings=[0.1])
    m2 = UserMemory.objects.create(user=user, raw="two", embeddings=[0.2])
    topics = [MemoryTopicAdapters.ensure_topic_path(user, p) for p in ["Khoj/RAG/BM25", "Khoj/RAG/RRF"]]
    MemoryTopicAdapters.link_memory_topics(user, m1.pk, [t.pk for t in topics])
    MemoryTopicAdapters.link_memory_topics(user, m1.pk, [t.pk for t in topics])
    MemoryTopicAdapters.link_memory_topics(user, m2.pk, [topics[0].pk])
    assert MemoryTopicLink.objects.count() == 3
    assert {t.pk for t in MemoryTopicAdapters.get_memory_topics(user, m1.pk)} == {t.pk for t in topics}
    m1.delete()
    assert MemoryTopicLink.objects.count() == 1
    topics[0].delete()
    assert UserMemory.objects.filter(pk=m2.pk).exists()
    assert MemoryTopicLink.objects.count() == 0


def test_links_recheck_stored_ownership_and_scope(scopes):
    user, other, _, a, b = scopes
    default = MemoryTopicAdapters.ensure_topic_path(user, "Default")
    topic_a = MemoryTopicAdapters.ensure_topic_path(user, "A", a)
    topic_b = MemoryTopicAdapters.ensure_topic_path(user, "B", b)
    foreign = MemoryTopicAdapters.ensure_topic_path(other, "Foreign")
    memory = UserMemory.objects.create(user=user, agent=a, raw="private", embeddings=[0.1])
    for ids, caller, caller_agent in [
        ([foreign.pk], user, None),
        ([topic_b.pk], user, None),
        ([default.pk], user, None),
        ([topic_a.pk], other, None),
        ([topic_a.pk], user, b),
    ]:
        with pytest.raises((PermissionDenied, ValidationError)):
            MemoryTopicAdapters.link_memory_topics(caller, memory.pk, ids, caller_agent)
    assert MemoryTopicLink.objects.count() == 0
    MemoryTopicAdapters.link_memory_topics(user, memory.pk, [topic_a.pk], a)
    # Model save also re-reads DB; a forged in-memory owner cannot bypass it.
    foreign.user = user
    with pytest.raises(ValidationError):
        MemoryTopicLink.objects.create(memory=memory, topic=foreign)


def test_database_unique_constraints(scopes):
    user = scopes[0]
    topic = MemoryTopicAdapters.ensure_topic_path(user, "x")
    with pytest.raises(IntegrityError), transaction.atomic():
        MemoryTopic.objects.create(user=user, name=" X ")
    memory = UserMemory.objects.create(user=user, raw="m", embeddings=[0.1])
    MemoryTopicLink.objects.create(memory=memory, topic=topic)
    with pytest.raises(IntegrityError), transaction.atomic():
        MemoryTopicLink.objects.create(memory=memory, topic=topic)


@pytest.fixture
def embedding_mock(monkeypatch):
    model = get_default_search_model()
    encoder = Mock()
    encoder.embed_query.return_value = [0.1, 0.2]
    monkeypatch.setattr(state, "embeddings_model", {model.name: encoder})
    return encoder


def test_incremental_write_explicit_topics(scopes, embedding_mock):
    user, _, _, a, _ = scopes
    memory = async_to_sync(MemoryTopicAdapters.save_memory_with_topics)(
        user, "explicit topic memory", agent=a, topic_paths=["Khoj/RAG/BM25", "Khoj/RAG/RRF", "Khoj/RAG/BM25"]
    )
    assert memory.agent_id == a.pk and memory.index_version == 1
    assert memory.memory_type == "unclassified" and len(memory.content_hash) == 64
    assert MemoryTopicLink.objects.filter(memory=memory).count() == 2
    assert embedding_mock.embed_query.call_count == 1


def test_incremental_write_atomic_failure(scopes, embedding_mock, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("Injected topic failure")

    monkeypatch.setattr(MemoryTopicAdapters, "link_memory_topics", fail)
    with pytest.raises(RuntimeError, match="Injected"):
        async_to_sync(MemoryTopicAdapters.save_memory_with_topics)(scopes[0], "fact", topic_paths=["a/b"])
    assert UserMemory.objects.count() == MemoryTopic.objects.count() == MemoryTopicLink.objects.count() == 0


def test_incremental_respects_disabled_memory(scopes, embedding_mock):
    user = scopes[0]
    UserConversationConfig.objects.create(user=user, enable_memory=False)
    with pytest.raises(PermissionDenied):
        async_to_sync(MemoryTopicAdapters.save_memory_with_topics)(user, "fact", topic_paths=["x"])
    assert UserMemory.objects.count() == 0
    assert embedding_mock.embed_query.call_count == 0


@pytest.mark.django_db(transaction=True)
def test_concurrent_topic_creation(scopes):
    user_id = scopes[0].pk

    def create(_):
        close_old_connections()
        try:
            from khoj.database.models import KhojUser

            return MemoryTopicAdapters.ensure_topic_path(KhojUser.objects.get(pk=user_id), "a/b/c").pk
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(create, range(2)))
    assert result[0] == result[1]
    assert MemoryTopic.objects.count() == 3


def test_unsaved_agent_is_not_default_scope(scopes):
    user = scopes[0]
    unsaved = Agent(name="Unpersisted", creator=user)
    with pytest.raises(PermissionDenied):
        MemoryTopicAdapters.ensure_topic_path(user, "Private", unsaved)
    assert MemoryTopic.objects.count() == 0


def test_default_reader_cannot_move_own_memory_to_another_agent(scopes):
    user, _, _, a, b = scopes
    memory = UserMemory.objects.create(user=user, agent=a, raw="A fact", embeddings=[0.1])
    topic_a = MemoryTopicAdapters.ensure_topic_path(user, "A", a)
    topic_b = MemoryTopicAdapters.ensure_topic_path(user, "B", b)
    with pytest.raises((PermissionDenied, ValidationError)):
        MemoryTopicAdapters.link_memory_topics(user, memory.pk, [topic_a.pk, topic_b.pk])
    # Entire operation rolls back, not just the bad second link.
    assert MemoryTopicLink.objects.count() == 0
    memory.refresh_from_db()
    assert memory.index_version == 0 and memory.content_hash is None


def test_unsaved_agent_rejected_by_model(scopes):
    with pytest.raises(ValidationError):
        MemoryTopic.objects.create(user=scopes[0], agent=Agent(name="Unpersisted"), name="Private")
