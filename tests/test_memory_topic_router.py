"""Real Topic Index fixtures: bounded matching and every permission path."""

from dataclasses import replace

import pytest
from asgiref.sync import async_to_sync
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test.utils import CaptureQueriesContext

from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import Agent, MemoryTopic, UserMemory
from khoj.processor.memory.config import MemoryConfig
from khoj.processor.memory.contracts import MemoryQueryPlan
from khoj.processor.memory.topic_router import MemoryTopicRouter
from tests.helpers import ChatModelFactory, UserFactory


@pytest.fixture
def scopes():
    user, other = UserFactory(), UserFactory()
    model = ChatModelFactory()
    default = Agent.objects.create(name="Khoj", chat_model=model, privacy_level=Agent.PrivacyLevel.PUBLIC)
    a = Agent.objects.create(name="A", chat_model=model, creator=user)
    b = Agent.objects.create(name="B", chat_model=model, creator=user)
    return user, other, default, a, b


def route(user, *, query="", hints=(), paths=(), entities=(), kind="fact_lookup", agent=None, config=None):
    plan = MemoryQueryPlan(
        query=query, topic_hints=hints, candidate_topic_paths=paths, explicit_entities=entities, task_kind=kind
    )
    return async_to_sync(MemoryTopicRouter().route)(plan=plan, user=user, agent=agent, config=config or MemoryConfig())


@pytest.mark.parametrize("mode", ["path", "name", "alias", "chinese_alias"])
def test_metadata_matches(scopes, mode):
    user = scopes[0]
    leaf = MemoryTopicAdapters.ensure_topic_path(user, "Khoj/RAG/BM25")
    leaf.aliases = ["Lexical Search", "词法检索"]
    leaf.save()
    args = (
        {"paths": ("Ｋｈｏｊ/RAG/BM25",)}
        if mode == "path"
        else {
            "query": {"name": "BM25 参数", "alias": "lexical search parameters", "chinese_alias": "词法检索参数"}[mode]
        }
    )
    result = route(user, **args)
    assert leaf.pk in result.selected_topic_ids
    assert result.matched_by[0] == {"path": "path", "name": "name", "alias": "alias", "chinese_alias": "alias"}[mode]
    assert result.coverage_unknown


def test_summary_expands_only_existing_tree(scopes):
    user = scopes[0]
    for path in ["Khoj/RAG/BM25", "Khoj/Provider"]:
        MemoryTopicAdapters.ensure_topic_path(user, path)
    MemoryTopicAdapters.ensure_topic_path(user, "Other/Hidden")
    result = route(user, query="总结 Khoj 的所有升级", hints=("Khoj",), kind="summarization")
    assert set(result.selected_topic_paths) == {"khoj", "khoj/rag", "khoj/rag/bm25", "khoj/provider"}
    shallow = route(user, hints=("Khoj",), kind="summarization", config=replace(MemoryConfig(), router_max_depth=1))
    assert shallow.selected_topic_paths == ("khoj",)


def test_ambiguity_and_explicit_project_disambiguation(scopes):
    user = scopes[0]
    a = MemoryTopicAdapters.ensure_topic_path(user, "Project-A/Search/BM25")
    b = MemoryTopicAdapters.ensure_topic_path(user, "Project-B/Search/BM25")
    result = route(user, hints=("BM25",))
    assert {a.pk, b.pk} <= set(result.selected_topic_ids)
    assert result.fallback_needed and set(result.ambiguous_topic_paths) == {a.canonical_path, b.canonical_path}
    resolved = route(user, hints=("BM25",), entities=("Project-A",))
    assert a.pk in resolved.selected_topic_ids and b.pk not in resolved.selected_topic_ids
    assert not resolved.ambiguous_topic_paths


def test_unmatched_unknown_and_legacy_coverage(scopes):
    user = scopes[0]
    UserMemory.objects.create(user=user, raw="legacy unlinked secret", embeddings=[0.1])
    result = route(user, hints=("Missing",))
    assert not result.selected_topic_ids and result.fallback_needed and result.coverage_unknown
    MemoryTopicAdapters.ensure_topic_path(user, "Known")
    result = route(user, hints=("Known",))
    assert result.coverage_unknown  # Matching metadata never proves coverage of unlinked memories.


def test_limits_dedup_stability_and_parent_budget(scopes):
    user = scopes[0]
    for i in range(10):
        MemoryTopicAdapters.ensure_topic_path(user, f"Root/Child{i}")
    config = replace(MemoryConfig(), router_max_topics=4)
    first = route(user, hints=("Root", "Root"), kind="summarization", config=config)
    second = route(user, hints=("Root",), kind="summarization", config=config)
    assert first == second and len(first.selected_topic_ids) == 4
    assert len(set(first.selected_topic_ids)) == 4 and first.fallback_needed
    leaf = MemoryTopicAdapters.ensure_topic_path(user, "Other/Search/BM25")
    parents = route(user, paths=(leaf.canonical_path,), config=replace(MemoryConfig(), router_max_parents=1))
    assert len(parents.parent_topic_ids) == 1


def test_alias_candidate_limit_signals_truncation(scopes):
    user = scopes[0]
    for i in range(6):
        t = MemoryTopicAdapters.ensure_topic_path(user, f"Project{i}/Search")
        t.aliases = ["Lookup"]
        t.save()
    result = route(user, hints=("Lookup",), config=replace(MemoryConfig(), router_max_alias_candidates=2))
    assert len(result.ambiguous_topic_paths) <= 2 and result.fallback_needed


@pytest.mark.parametrize("mode", ["path", "name", "alias", "children"])
def test_user_agent_scope_on_all_matching_paths(scopes, mode):
    user, other, default, a, b = scopes
    topics = []
    for owner, agent in [(user, None), (user, a), (user, b), (other, None)]:
        t = MemoryTopicAdapters.ensure_topic_path(owner, "Private/Search", agent)
        t.aliases = ["Alias"]
        t.save()
        topics.append(t)
    args = {
        "path": {"paths": ("Private/Search",)},
        "name": {"hints": ("Search",)},
        "alias": {"hints": ("Alias",)},
        "children": {"hints": ("Private",), "kind": "summarization"},
    }[mode]
    restricted = route(user, agent=a, **args)
    assert topics[1].pk in restricted.selected_topic_ids
    assert not {topics[i].pk for i in (0, 2, 3)} & set(restricted.selected_topic_ids)
    visible = route(user, agent=default, **args)
    assert {t.pk for t in topics[:3]} <= set(visible.selected_topic_ids)
    assert topics[3].pk not in visible.selected_topic_ids
    with pytest.raises(PermissionDenied):
        route(other, agent=a, **args)


def test_missing_foreign_topics_do_not_leak(scopes):
    user, other, _, a, b = scopes
    MemoryTopicAdapters.ensure_topic_path(other, "Foreign/Secret")
    MemoryTopicAdapters.ensure_topic_path(user, "Private/Secret", b)
    result = route(user, hints=("Secret",), agent=a)
    assert result.selected_topic_ids == () and result.ambiguous_topic_paths == ()


def test_metadata_only_sql_and_bounded_queries(scopes):
    user = scopes[0]
    leaf = MemoryTopicAdapters.ensure_topic_path(user, "Khoj/RAG/BM25")
    # Capture sync ORM calls directly (async route delegates to this adapter on its ORM thread).
    with CaptureQueriesContext(connection) as captured:
        result = MemoryTopicRouter().route_sync(
            plan=MemoryQueryPlan(query="BM25", topic_hints=("BM25",)), user=user, config=MemoryConfig()
        )
    assert leaf.pk in result.selected_topic_ids
    sql = "\n".join(q["sql"].lower() for q in captured)
    assert "database_usermemory" not in sql and "database_entry" not in sql
    assert "embedding" not in sql and "bm25(" not in sql and "description" not in sql
    assert len(captured) < 40


def test_archived_topics_and_word_substrings_not_selected(scopes):
    user = scopes[0]
    t = MemoryTopicAdapters.ensure_topic_path(user, "RAG")
    assert not route(user, query="paragraph").selected_topic_ids
    t.status = MemoryTopic.Status.ARCHIVED
    t.save()
    assert not route(user, hints=("RAG",)).selected_topic_ids


def test_name_alias_collision_reports_ambiguity(scopes):
    user = scopes[0]
    a = MemoryTopicAdapters.ensure_topic_path(user, "A/Lookup")
    b = MemoryTopicAdapters.ensure_topic_path(user, "B/Search")
    b.aliases = ["Lookup"]
    b.save()
    result = route(user, hints=("Lookup",))
    assert {a.canonical_path, b.canonical_path} <= set(result.ambiguous_topic_paths)
    assert result.fallback_needed


def test_exact_path_does_not_drop_independent_topic_hint(scopes):
    user = scopes[0]
    a = MemoryTopicAdapters.ensure_topic_path(user, "A/Search/BM25")
    b = MemoryTopicAdapters.ensure_topic_path(user, "B/Provider")
    result = route(user, paths=("A/Search/BM25",), hints=("Provider",))
    assert {a.pk, b.pk} <= set(result.selected_topic_ids)


def test_nonboundary_substrings_do_not_starve_bounded_candidates(scopes):
    user = scopes[0]
    for name in ["a", "b", "c"]:
        MemoryTopicAdapters.ensure_topic_path(user, name)
    topic = MemoryTopicAdapters.ensure_topic_path(user, "ZebraDB")
    result = route(user, query="ZebraDB parameters", config=replace(MemoryConfig(), router_max_alias_candidates=2))
    assert topic.pk in result.selected_topic_ids


@pytest.mark.parametrize(
    "alias,query",
    [
        ("Lexical Search", "lexical search"),
        ("ＢＭ２５", "BM25"),
        ("C++", "C++ 的参数"),
        ("foo.bar", "foo.bar"),
        ("a[0]", "a[0]"),
    ],
)
def test_alias_normalization_and_regex_literal_safety(scopes, alias, query):
    user = scopes[0]
    topic = MemoryTopicAdapters.ensure_topic_path(user, "Topic")
    topic.aliases = [alias]
    topic.save()
    assert topic.pk in route(user, query=query).selected_topic_ids
