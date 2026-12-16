"""Memory-specific lexical search: real extension coverage is explicitly opt-in."""

import os
from dataclasses import replace
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection, transaction

from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.management.commands.setup_memory_bm25_index import (
    INDEX_NAME,
    index_status,
    inspect_database,
    prerequisites,
)
from khoj.database.models import UserMemory
from khoj.processor.memory.bm25 import MemoryBM25Unavailable, search_memory_with_bm25
from khoj.processor.memory.contracts import MemoryRetrievalMode, TopicRoutingResult
from tests import test_memory_retrieval as retrieval_tests
from tests.test_memory_retrieval import NOW, memory, retrieve

world = retrieval_tests.world


@pytest.mark.parametrize("limit", [-1, True, 1.2, 100001])
def test_invalid_limits(world, limit):
    with pytest.raises(ValueError):
        search_memory_with_bm25(query="BM25", user=world.u, agent=None, max_results=limit)


def test_empty_query_does_not_require_index(world):
    assert search_memory_with_bm25(query="  ", user=world.u, agent=None) == ()
    assert search_memory_with_bm25(query="BM25", user=world.u, agent=None, max_results=0) == ()


@pytest.mark.parametrize("strict", [True, False])
def test_missing_backend_degradation(world, strict):
    memory(world)
    with patch("khoj.processor.memory.bm25.inspect_database", side_effect=DatabaseError("backend unavailable")):
        if strict:
            with pytest.raises(MemoryBM25Unavailable):
                retrieve(world, retrieval_mode=MemoryRetrievalMode.HYBRID, index_strict=True)
        else:
            result = retrieve(world, retrieval_mode=MemoryRetrievalMode.HYBRID)
            assert result.actual_mode == "vector"
            assert result.degraded_sources == ("bm25",)
            assert len(result.memories) == 1
    assert UserMemory.objects.count() == 1  # Failed backend must not poison caller transaction.


def test_bm25_only_failure_never_calls_embedding(world):
    with patch("khoj.processor.memory.bm25.inspect_database", side_effect=DatabaseError("missing pg_search")):
        result = retrieve(world, retrieval_mode=MemoryRetrievalMode.BM25)
    assert result.actual_mode == "none" and result.memories == () and world.calls == []


real = pytest.mark.skipif(
    os.getenv("KHOJ_TEST_BM25") != "1", reason="requires disposable pg_search 0.26.x DB; set KHOJ_TEST_BM25=1"
)


@pytest.fixture
def memory_index():
    assert str(connection.settings_dict["NAME"]).startswith("test_")
    env = inspect_database(connection)
    assert not prerequisites(env), prerequisites(env)
    call_command("setup_memory_bm25_index", "--create", stdout=StringIO())
    assert index_status(inspect_database(connection))[0] == "ready"


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_real_index_lifecycle_dryrun_check_idempotency():
    assert str(connection.settings_dict["NAME"]).startswith("test_")
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexname,indexdef FROM pg_indexes WHERE tablename='database_entry' ORDER BY indexname")
        before = cursor.fetchall()
    output = StringIO()
    call_command("setup_memory_bm25_index", "--dry-run", stdout=output)
    assert INDEX_NAME in output.getvalue() and "Preview" in output.getvalue()
    call_command("setup_memory_bm25_index", "--create", stdout=StringIO())
    call_command("setup_memory_bm25_index", "--create", stdout=output)
    assert "already exists" in output.getvalue()
    check = StringIO()
    call_command("setup_memory_bm25_index", "--check", stdout=check)
    assert "ready:" in check.getvalue()
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexname,indexdef FROM pg_indexes WHERE tablename='database_entry' ORDER BY indexname")
        assert cursor.fetchall() == before


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_real_sql_acl_topics_status_time_and_rank(world, memory_index):
    w = world
    memory(w, user=w.other)
    memory(w, agent=w.b)
    memory(w, agent=w.a, status="superseded")
    memory(w, agent=w.a, expires_at=NOW)
    memory(w, agent=w.a, valid_from=NOW.replace(year=2027))
    good = memory(w, agent=w.a)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "BM25", w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, good.pk, [topic.pk], w.a)
    another = memory(w, agent=w.a)
    rows = search_memory_with_bm25(query="BM25", user=w.u, agent=w.a, topic_ids=(topic.pk,), max_results=1, now=NOW)
    assert [h.memory_id for h in rows] == [good.pk] and rows[0].rank == 1
    assert rows[0].source == "bm25" and rows[0].score >= 0
    result = retrieve(w, agent=w.a, retrieval_mode=MemoryRetrievalMode.HYBRID)
    assert {m.pk for m in result.memories} == {good.pk, another.pk}
    assert result.actual_mode == "hybrid"
    default = search_memory_with_bm25(query="BM25", user=w.u, agent=w.default, now=NOW)
    assert len(default) == 3


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "query", ["BM25", "BM25'); DROP TABLE database_usermemory; --", "BM25 AND (:* !@#)", "BM25 " * 5000, "花生过敏"]
)
def test_real_literal_special_long_and_chinese(world, memory_index, query):
    saved = memory(world, raw="BM25 花生过敏")
    hits = search_memory_with_bm25(query=query, user=world.u, agent=None, now=NOW)
    assert [h.memory_id for h in hits] == [saved.pk]
    assert UserMemory.objects.filter(pk=saved.pk).exists()


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_real_missing_index_reports_unavailable_without_creating(world):
    # Transaction-local rename preserves any existing managed index after rollback.
    env = inspect_database(connection)
    if index_status(env)[0] == "missing":
        with pytest.raises(MemoryBM25Unavailable):
            search_memory_with_bm25(query="BM25", user=world.u, agent=None)
    else:
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f'ALTER INDEX "{INDEX_NAME}" RENAME TO "memory_test_unmanaged"')
            with pytest.raises(MemoryBM25Unavailable):
                search_memory_with_bm25(query="BM25", user=world.u, agent=None)
            transaction.set_rollback(True)


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_degraded_hybrid_keeps_preplanned_unlinked_fallback(world, memory_index, monkeypatch):
    w = world
    linked = memory(w, agent=w.a, raw="unrelated")
    legacy = memory(w, agent=w.a)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "BM25", w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, linked.pk, [topic.pk], w.a)
    monkeypatch.setattr("khoj.utils.state.embeddings_model", {})
    result = retrieve(
        w,
        agent=w.a,
        retrieval_mode=MemoryRetrievalMode.HYBRID,
        routing=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False),
    )
    assert [m.pk for m in result.memories] == [legacy.pk]
    assert result.degraded_sources == ("dense",) and result.actual_mode == "bm25"


def test_index_definition_conflicts_are_not_ready(world):
    from khoj.database.management.commands.setup_bm25_index import IndexInfo

    env = inspect_database(connection)
    from khoj.database.management.commands.setup_memory_bm25_index import index_expressions

    expressions = list(index_expressions())
    expressions[1] += "::pdb.icu"
    index = IndexInfo(
        INDEX_NAME, env.table_oid, "paradedb", True, True, True, tuple(expressions), None, (), False, "synthetic"
    )
    ready = replace(env, indexes=(index,))
    assert index_status(ready)[0] == "ready"
    for change in [
        dict(table_oid=0),
        dict(valid=False),
        dict(predicate="status='active'"),
        dict(options=("key_field=id",)),
        dict(expressions=tuple([expressions[0], '"r a w"::pdb.icu', *expressions[2:]])),
    ]:
        assert index_status(replace(ready, indexes=(replace(index, **change),)))[0] != "ready"


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "invalid",
    [
        {"status": "retracted"},
        {"status": "superseded"},
        {"valid_from": NOW.replace(year=2027)},
        {"valid_to": NOW},
        {"expires_at": NOW},
    ],
)
def test_real_bm25_validity_before_topk(world, memory_index, invalid):
    memory(world, **invalid)
    saved = memory(world)
    result = search_memory_with_bm25(query="BM25", user=world.u, agent=None, max_results=1, now=NOW)
    assert [h.memory_id for h in result] == [saved.pk]


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_real_forged_topic_and_cross_scope_links_fail_closed(world, memory_index):
    from khoj.database.models import MemoryTopicLink

    w = world
    saved = memory(w, agent=w.a)
    for owner, agent in [(w.other, None), (w.u, w.b)]:
        topic = MemoryTopicAdapters.ensure_topic_path(owner, "Foreign", agent)
        MemoryTopicLink.objects.bulk_create([MemoryTopicLink(memory=saved, topic=topic)])
        assert search_memory_with_bm25(query="BM25", user=w.u, agent=w.a, topic_ids=[topic.pk], now=NOW) == ()


@real
@pytest.mark.bm25_integration
@pytest.mark.django_db(transaction=True)
def test_dryrun_rejects_missing_index_columns_without_ddl(world):
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('ALTER TABLE "database_usermemory" RENAME COLUMN "raw" TO "raw_test_renamed"')
        with pytest.raises(CommandError, match="missing required index columns"):
            call_command("setup_memory_bm25_index", "--dry-run", stdout=StringIO())
        transaction.set_rollback(True)
