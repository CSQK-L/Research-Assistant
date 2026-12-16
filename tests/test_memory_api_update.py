"""Manual PUT retains identity and metadata, and never deletes before embedding."""

import pytest
from asgiref.sync import async_to_sync

from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import UserMemory
from khoj.processor.memory.lifecycle import update_memory_in_place
from tests.test_memory_retrieval import memory
from tests.test_memory_retrieval import world as world_fixture

world = world_fixture


def test_in_place_identity_agent_topics_source(world):
    w = world
    m = memory(w, agent=w.a, raw="before", source_turn_id="original")
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Khoj", w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, m.pk, [topic.pk], w.a)
    version = m.index_version
    result = async_to_sync(update_memory_in_place)(user=w.u, memory_id=m.pk, raw="after")
    result.refresh_from_db()
    assert result.pk == m.pk and result.agent_id == w.a.pk and result.user_id == w.u.pk
    assert result.source_turn_id == "original" and result.topic_links.get().topic_id == topic.pk
    assert result.raw == "after" and result.embeddings.tolist() == [1, 0, 0]
    assert result.search_model_id == w.search.pk and result.content_hash and result.index_version > version


def test_embedding_failure_keeps_original(world, monkeypatch):
    m = memory(world, raw="before")
    from khoj.utils import state

    monkeypatch.setattr(
        state.embeddings_model[world.search.name],
        "embed_query",
        lambda text: (_ for _ in ()).throw(RuntimeError("embedding")),
    )
    with pytest.raises(RuntimeError):
        async_to_sync(update_memory_in_place)(user=world.u, memory_id=m.pk, raw="after")
    m.refresh_from_db()
    assert m.raw == "before" and UserMemory.objects.count() == 1


def test_other_user_id_rejected(world):
    m = memory(world, user=world.other)
    with pytest.raises(PermissionError):
        async_to_sync(update_memory_in_place)(user=world.u, memory_id=m.pk, raw="after")


def test_database_failure_does_not_delete_old_memory(world, monkeypatch):
    m = memory(world, raw="before")
    original = UserMemory.save

    def fail(self, *args, **kwargs):
        if self.raw == "after":
            raise RuntimeError("write failed")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(UserMemory, "save", fail)
    with pytest.raises(RuntimeError):
        async_to_sync(update_memory_in_place)(user=world.u, memory_id=m.pk, raw="after")
    m.refresh_from_db()
    assert m.raw == "before" and UserMemory.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_actual_put_route_keeps_id_agent_topic(world):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from starlette.authentication import AuthCredentials, AuthenticationBackend, SimpleUser
    from starlette.middleware.authentication import AuthenticationMiddleware

    from khoj.routers.api_memories import api_memories

    m = memory(world, agent=world.a, raw="before")

    class Auth(AuthenticationBackend):
        async def authenticate(self, conn):
            identity = SimpleUser("memory")
            identity.object = world.u
            return AuthCredentials(["authenticated"]), identity

    app = FastAPI()
    app.include_router(api_memories, prefix="/api/memories")
    app.add_middleware(AuthenticationMiddleware, backend=Auth())
    with TestClient(app) as client:
        response = client.put(f"/api/memories/{m.pk}", json={"raw": "after"})
        assert response.status_code == 200, response.text
        assert response.json()["id"] == m.pk
    m.refresh_from_db()
    assert m.agent_id == world.a.pk and m.raw == "after"
