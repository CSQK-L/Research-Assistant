"""Real pgvector/ORM tests; only the external embedding provider is replaced."""

import json
import os
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from asgiref.sync import async_to_sync
from django.core.exceptions import PermissionDenied
from django.db import connection
from django.test.utils import CaptureQueriesContext

from khoj.database.adapters.memory import MemoryTopicAdapters
from khoj.database.models import Agent, MemoryTopicLink, SearchModelConfig, UserMemory
from khoj.processor.memory.config import MemoryConfig, load_memory_config
from khoj.processor.memory.contracts import MemoryHit, MemoryQueryPlan, MemoryRetrievalMode, TopicRoutingResult
from khoj.processor.memory.query_analyzer import MemoryQueryAnalyzer
from khoj.processor.memory.retrieval import MemoryRetriever, authorized_memory_queryset, scoped_memory_queryset
from khoj.processor.memory.topic_router import MemoryTopicRouter
from khoj.utils import state
from tests.helpers import ChatModelFactory, UserFactory

NOW = datetime(2026, 10, 31, 12, tzinfo=timezone.utc)


@pytest.fixture
def world(monkeypatch):
    u, other = UserFactory(), UserFactory()
    model = ChatModelFactory()
    default = Agent.objects.create(name="Khoj", chat_model=model, privacy_level=Agent.PrivacyLevel.PUBLIC)
    a = Agent.objects.create(name="A1", chat_model=model, creator=u)
    b = Agent.objects.create(name="A2", chat_model=model, creator=u)
    search = SearchModelConfig.objects.create(name="default")
    calls = []

    def embed(query):
        calls.append(query)
        return [1.0, 0.0, 0.0]

    monkeypatch.setattr(state, "embeddings_model", {search.name: SimpleNamespace(embed_query=embed)})
    return SimpleNamespace(u=u, other=other, default=default, a=a, b=b, search=search, calls=calls)


def memory(w, **kw):
    return UserMemory.objects.create(
        **(dict(user=w.u, raw="BM25 params", embeddings=[1.0, 0.0, 0.0], search_model=w.search) | kw)
    )


def retrieve(w, *, agent=None, plan=None, routing=None, **config):
    return async_to_sync(MemoryRetriever(MemoryConfig(**config)).retrieve)(
        user=w.u,
        agent=agent,
        plan=plan or MemoryQueryPlan(query="BM25", retrieval_queries=("semantic BM25",)),
        routing_result=routing or TopicRoutingResult(),
        now=NOW,
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "superseded"),
        ("status", "retracted"),
        ("valid_from", NOW + timedelta(seconds=1)),
        ("valid_to", NOW),
        ("expires_at", NOW),
    ],
)
def test_active_validity_applies_before_dense_limit(world, field, value):
    w = world
    memory(w, **{field: value})
    valid = memory(w)
    result = retrieve(w, dense_top_k=1)
    assert [m.pk for m in result.memories] == [valid.pk]


def test_acl_default_custom_and_topk_starvation(world):
    w = world
    memory(w, user=w.other)
    other_agent = memory(w, agent=w.b)
    global_memory = memory(w)
    own = memory(w, agent=w.a)
    assert [m.pk for m in retrieve(w, agent=w.a, dense_top_k=1).memories] == [own.pk]
    assert {m.pk for m in retrieve(w, agent=w.default).memories} == {global_memory.pk, own.pk, other_agent.pk}
    with pytest.raises(PermissionDenied):
        async_to_sync(MemoryRetriever().retrieve)(
            user=w.other, agent=w.a, plan=MemoryQueryPlan(query="BM25"), routing_result=TopicRoutingResult()
        )
    forged = Agent(pk=w.a.pk, name="Khoj", privacy_level=Agent.PrivacyLevel.PUBLIC)
    assert [m.pk for m in retrieve(w, agent=forged).memories] == [own.pk]


def test_topics_forged_links_and_unlinked_fallback(world):
    w = world
    good = memory(w, agent=w.a)
    legacy = memory(w, agent=w.a)
    excluded = memory(w, agent=w.a)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "BM25", w.a)
    unrelated = MemoryTopicAdapters.ensure_topic_path(w.u, "Other", w.a)
    foreign = MemoryTopicAdapters.ensure_topic_path(w.other, "BM25")
    MemoryTopicAdapters.link_memory_topics(w.u, good.pk, [topic.pk], w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, excluded.pk, [unrelated.pk], w.a)
    # Simulate corrupted link inserted outside model validation.
    MemoryTopicLink.objects.bulk_create([MemoryTopicLink(memory=excluded, topic=foreign)])
    base = authorized_memory_queryset(user=w.u, agent=w.a, now=NOW)
    assert (
        list(scoped_memory_queryset(base, user=w.u, agent=w.a, topic_ids=[foreign.pk]).values_list("pk", flat=True))
        == []
    )
    result = retrieve(
        w,
        agent=w.a,
        routing=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False),
        fallback_top_k=1,
    )
    assert {m.pk for m in result.memories} == {good.pk, legacy.pk}
    assert result.fallback_used


def test_dense_model_and_dimension_safety_and_one_embedding(world):
    w = world
    memory(w, search_model=SearchModelConfig.objects.create(name="other"), embeddings=[1.0, 0.0])
    memory(w, embeddings=[1.0, 0.0])
    memory(w, search_model=None)
    valid = memory(w)
    result = retrieve(w)
    assert [m.pk for m in result.memories] == [valid.pk]
    assert w.calls == ["semantic BM25"]


def test_structured_constraints_and_smalltalk(world):
    w = world
    allergy = memory(w, raw="用户对花生过敏", memory_type="constraint", embeddings=[0.0, 1.0, 0.0])
    memory(w, memory_type="core_profile", agent=w.b)
    plan = MemoryQueryPlan(query="推荐早餐", required_slots=("dietary_constraints",), include_global_constraints=True)
    result = retrieve(w, plan=plan, structured_reserved=1, final_top_k=1)
    assert [m.pk for m in result.memories] == [allergy.pk]
    assert ("structured", 1) in result.hits[0].source_ranks
    result = retrieve(w, plan=MemoryQueryPlan(query="你好", task_kind="smalltalk", include_global_constraints=True))
    assert result.memories == () and w.calls == ["推荐早餐"]


def test_hydration_revalidates_and_keeps_order(world):
    w = world
    good = memory(w)
    bad = memory(w, user=w.other)
    revoked = memory(w, status="retracted")
    candidates = (MemoryHit(good.pk, "dense", 1), MemoryHit(bad.pk, "dense", 2), MemoryHit(revoked.pk, "dense", 3))
    with patch("khoj.processor.memory.retrieval.dense_candidates", return_value=candidates):
        result = retrieve(w)
    assert [m.pk for m in result.memories] == [good.pk]
    assert [h.memory_id for h in result.hits] == [good.pk]
    assert result.filtered_count == 2


@pytest.mark.parametrize("mode,expected", [("vector", {"dense"}), ("bm25", {"bm25"}), ("hybrid", {"dense", "bm25"})])
def test_modes_do_not_call_other_backends(world, mode, expected):
    w = world
    m = memory(w)

    def dense(*args, **kwargs):
        assert "dense" in expected
        return (MemoryHit(m.pk, "dense", 1),)

    def bm25(*args, **kwargs):
        assert "bm25" in expected
        return (MemoryHit(m.pk, "bm25", 1),)

    with (
        patch("khoj.processor.memory.retrieval.dense_candidates", dense),
        patch("khoj.processor.memory.retrieval.bm25_candidates", bm25),
    ):
        result = retrieve(w, retrieval_mode=MemoryRetrievalMode(mode))
    assert {s for s, _ in result.hits[0].source_ranks} == expected
    assert result.actual_mode == mode
    assert len(w.calls) == int("dense" in expected)


def test_empty_and_config_isolation(world, monkeypatch):
    assert retrieve(world).memories == ()
    monkeypatch.setenv("KHOJ_RETRIEVAL_MODE", "hybrid")
    monkeypatch.setenv("KHOJ_MEMORY_DENSE_TOP_K", "3")
    assert load_memory_config().dense_top_k == 3
    assert load_memory_config().retrieval_mode.value == "vector"
    with pytest.raises(ValueError):
        replace(MemoryConfig(), final_top_k=100001)


def test_structured_dietary_does_not_reserve_unrelated_constraint(world):
    w = world
    allergy = memory(w, raw="花生过敏", memory_type="constraint", importance=0.1, embeddings=[0.0, 1.0, 0.0])
    memory(w, raw="项目必须使用 Python 3.12", memory_type="constraint", importance=1.0)
    result = retrieve(
        w,
        plan=MemoryQueryPlan(
            query="推荐早餐", required_slots=("dietary_constraints",), include_global_constraints=True
        ),
        structured_reserved=1,
        final_top_k=1,
    )
    assert [m.pk for m in result.memories] == [allergy.pk]


def test_structured_respects_custom_agent_and_validity(world):
    w = world
    memory(w, agent=w.b, memory_type="constraint", importance=1.0)
    memory(w, agent=w.a, memory_type="constraint", status="retracted", importance=1.0)
    own = memory(w, agent=w.a, memory_type="constraint")
    result = retrieve(w, agent=w.a, plan=MemoryQueryPlan(query="推荐", include_global_constraints=True), final_top_k=1)
    assert [m.pk for m in result.memories] == [own.pk]


def test_hydration_order_and_concurrent_revocation(world):
    w = world
    first, second, revoked = memory(w), memory(w), memory(w)

    def candidates(*args, **kwargs):
        UserMemory.objects.filter(pk=revoked.pk).update(status="retracted")
        return tuple(MemoryHit(pk, "dense", i) for i, pk in enumerate([second.pk, revoked.pk, first.pk], 1))

    with patch("khoj.processor.memory.retrieval.dense_candidates", candidates):
        result = retrieve(w)
    assert [m.pk for m in result.memories] == [second.pk, first.pk]
    assert [h.rank for h in result.hits] == [1, 2]
    assert result.filtered_count == 1


def test_body_queries_are_bounded_and_embedding_is_shared(world):
    w = world
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "BM25", w.a)
    linked = memory(w, agent=w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, linked.pk, [topic.pk], w.a)
    for _ in range(6):
        memory(w, agent=w.a)
    with CaptureQueriesContext(connection) as captured:
        result = MemoryRetriever(MemoryConfig(dense_top_k=1, fallback_top_k=2)).retrieve_sync(
            user=w.u,
            agent=w.a,
            plan=MemoryQueryPlan(query="BM25"),
            routing_result=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=True),
            now=NOW,
        )
    assert len(result.hits) <= 3 and w.calls == ["BM25"]
    distances = [q["sql"] for q in captured if "<=>" in q["sql"]]
    assert len(distances) == 2 and all("LIMIT" in q for q in distances)
    body_reads = [q["sql"] for q in captured if '"database_usermemory"."raw"' in q["sql"]]
    assert len(body_reads) == 1


@pytest.mark.parametrize("failure", ["openai", "huggingface"])
def test_embedding_provider_outages_degrade_hybrid(world, failure):
    import httpx
    import openai
    from tenacity import RetryError

    w = world
    saved = memory(w)

    def embed(_):
        if failure == "openai":
            raise openai.APIConnectionError(request=httpx.Request("POST", "https://example.test"))
        raise RetryError(None)

    state.embeddings_model[w.search.name].embed_query = embed
    with patch("khoj.processor.memory.retrieval.bm25_candidates", return_value=(MemoryHit(saved.pk, "bm25", 1),)):
        result = retrieve(w, retrieval_mode=MemoryRetrievalMode.HYBRID)
    assert [m.pk for m in result.memories] == [saved.pk]
    assert result.actual_mode == "bm25" and result.degraded_sources == ("dense",)


def test_corrupt_default_agent_topic_link_rejected(world):
    from khoj.database.models import MemoryTopic

    w = world
    saved = memory(w, agent=w.default)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Bad")
    MemoryTopic.objects.filter(pk=topic.pk).update(agent=w.default, scope_key=f"agent:{w.default.pk}")
    MemoryTopicLink.objects.bulk_create([MemoryTopicLink(memory=saved, topic=topic)])
    qs = scoped_memory_queryset(
        authorized_memory_queryset(user=w.u, agent=w.default, now=NOW), user=w.u, agent=w.default, topic_ids=[topic.pk]
    )
    assert list(qs) == []


def test_structured_dietary_slots_restrict_even_selected_topics(world):
    w = world
    unrelated = memory(w, agent=w.a, raw="Project must use Python", memory_type="constraint", importance=1.0)
    allergy = memory(w, agent=w.a, raw="花生过敏", memory_type="constraint", importance=0.1)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Project", w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, unrelated.pk, [topic.pk], w.a)
    result = retrieve(
        w,
        agent=w.a,
        plan=MemoryQueryPlan(
            query="推荐早餐", required_slots=("dietary_constraints",), include_global_constraints=True
        ),
        routing=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False),
        structured_top_k=1,
        structured_reserved=1,
        final_top_k=1,
    )
    assert [m.pk for m in result.memories] == [allergy.pk]


@pytest.mark.parametrize("memory_type", ["constraint", "core_profile", "active_task"])
def test_preferred_structured_type_retains_related_topic_candidate(world, memory_type):
    w = world
    saved = memory(w, agent=w.a, memory_type=memory_type)
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Project", w.a)
    MemoryTopicAdapters.link_memory_topics(w.u, saved.pk, [topic.pk], w.a)
    result = retrieve(
        w,
        agent=w.a,
        plan=MemoryQueryPlan(query="Project", preferred_types=(memory_type,)),
        routing=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False),
    )
    assert [m.pk for m in result.memories] == [saved.pk]
    assert ("structured", 1) in result.hits[0].source_ranks


@pytest.mark.parametrize(
    "mode",
    [
        "vector",
        pytest.param("bm25", marks=pytest.mark.bm25_integration),
        pytest.param("hybrid", marks=pytest.mark.bm25_integration),
    ],
)
@pytest.mark.parametrize("query", ["继续刚才的工作", "RRF 参数"])
def test_a01_grounded_context_reaches_body_search(world, mode, query):
    if mode != "vector" and os.getenv("KHOJ_TEST_BM25") != "1":
        pytest.skip("requires existing disposable Memory BM25 index; set KHOJ_TEST_BM25=1")
    from khoj.processor.memory.bm25 import bm25_candidates
    from khoj.processor.memory.retrieval import dense_candidates

    w = world
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "FactTopic", w.a)
    topic.aliases = ["RRF"]
    topic.save()
    target = memory(w, agent=w.a, raw="RRF k 60", memory_type="unclassified")
    MemoryTopicAdapters.link_memory_topics(w.u, target.pk, [topic.pk], w.a)
    # All contain the keyword; scope/validity must still exclude them.
    for fields in [dict(user=w.other), dict(agent=w.b), dict(agent=w.a, status="retracted")]:
        memory(w, raw="RRF k 60", **fields)
    llm = SimpleNamespace(
        analyze_query=AsyncMock(
            return_value=json.dumps(
                dict(
                    task_kind="task_continuation",
                    explicit_entities=["RRF"],
                    topic_hints=["RRF"],
                    unresolved_references=[],
                )
            )
        )
    )
    analyzer, router = MemoryQueryAnalyzer(llm), MemoryTopicRouter()
    config = MemoryConfig(retrieval_mode=MemoryRetrievalMode(mode), index_strict=True)

    async def chain():
        plan = await analyzer.analyze(
            query=query,
            chat_history=[{"role": "user", "content": "我们正在检查 RRF 参数。"}],
            user=w.u,
            agent=w.a,
            config=config,
            now=NOW,
        )
        routing = await router.route(plan=plan, user=w.u, agent=w.a, config=config)
        result = await MemoryRetriever(config).retrieve(
            user=w.u,
            agent=w.a,
            plan=plan,
            routing_result=routing,
            now=NOW,
        )
        return plan, routing, result

    with (
        patch.object(analyzer, "analyze", wraps=analyzer.analyze) as analysis,
        patch.object(router, "route", wraps=router.route) as routing_call,
        patch("khoj.processor.memory.retrieval.dense_candidates", wraps=dense_candidates) as dense,
        patch("khoj.processor.memory.retrieval.bm25_candidates", wraps=bm25_candidates) as lexical,
    ):
        plan, routing, result = async_to_sync(chain)()
    assert plan.explicit_entities == ("RRF",) and not plan.unresolved_references
    assert "RRF" in plan.retrieval_queries or query == "RRF 参数"
    assert routing.selected_topic_ids == (topic.pk,)
    assert analysis.await_count == routing_call.await_count == 1
    assert llm.analyze_query.await_count == int(query == "继续刚才的工作")
    assert dict(result.source_counts)["structured"] == 0
    assert [m.pk for m in result.memories] == [target.pk]
    if mode in {"vector", "hybrid"}:
        assert len(w.calls) == 1 and "RRF" in w.calls[0]
        assert query in w.calls[0]  # Preserve the explicit question's semantic content.
        assert 1 <= dense.call_count <= 2  # Preplanned scoped + bounded fallback, shared embedding.
    else:
        assert not w.calls and not dense.called
    if mode in {"bm25", "hybrid"}:
        assert 1 <= lexical.call_count <= 2
        assert all("RRF" in call.kwargs["query"] for call in lexical.call_args_list)
        if query.startswith("继续"):
            assert all(call.kwargs["query"] == "RRF" for call in lexical.call_args_list)
        assert result.actual_mode == mode
    else:
        assert not lexical.called


def test_a01_no_context_preserves_unknown_bounded_fallback(world):
    w = world
    for _ in range(6):
        memory(w, agent=w.a)
    llm = SimpleNamespace(analyze_query=AsyncMock(side_effect=AssertionError("unexpected planner call")))
    plan = async_to_sync(MemoryQueryAnalyzer(llm).analyze)(query="继续之前的项目", config=MemoryConfig(), now=NOW)
    routing = MemoryTopicRouter().route_sync(plan=plan, user=w.u, agent=w.a)
    result = retrieve(w, agent=w.a, plan=plan, routing=routing, dense_top_k=2)
    assert not plan.explicit_entities and not plan.topic_hints
    assert plan.unresolved_references and not routing.selected_topic_ids
    assert not llm.analyze_query.called and w.calls == [plan.query]
    assert result.fallback_used and len(result.hits) == 2
    assert dict(result.source_counts) == {"structured": 0, "dense": 2}


@pytest.mark.parametrize("scoped", [False, True])
@pytest.mark.parametrize("allergy_text", ["用户对花生过敏。", "Cannot eat walnuts.", "Avoid hazelnuts."])
def test_a02_minutes_cannot_displace_allergy_at_default_quota(world, scoped, allergy_text):
    w = world
    w.search.bi_encoder_confidence_threshold = 0.2
    w.search.save()
    allergy = memory(
        w, agent=w.a, raw=allergy_text, memory_type="constraint", importance=0.1, embeddings=[0.0, 1.0, 0.0]
    )
    distractions = [
        memory(w, agent=w.a, raw=f"Project build must finish in {n} minutes.", memory_type="constraint", importance=1.0)
        for n in [10, 20, 30, 40]
    ]
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Project", w.a)
    for item in [allergy, *distractions]:
        MemoryTopicAdapters.link_memory_topics(w.u, item.pk, [topic.pk], w.a)
    plan = async_to_sync(MemoryQueryAnalyzer().analyze)(
        query="推荐适合我的早餐。",
        config=MemoryConfig(analyzer_mode="rules"),
        now=NOW,
    )
    routing = TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False) if scoped else None
    result = retrieve(w, agent=w.a, plan=plan, routing=routing)
    assert MemoryConfig().structured_top_k == 4
    assert dict(result.source_counts)["structured"] == 1
    assert dict(result.source_counts)["dense"] == 4  # Allergy cannot enter through Dense.
    hit = next(h for h in result.hits if h.memory_id == allergy.pk)
    assert hit.source_ranks == (("structured", 1),)
    assert len({h.memory_id for h in result.hits}) == len(result.hits)
    assert len(result.hits) <= MemoryConfig().final_top_k
    assert all("structured" not in dict(h.source_ranks) for h in result.hits if h.memory_id != allergy.pk)


@pytest.mark.parametrize(
    "raw,relevant",
    [
        ("nut allergy", True),
        ("nuts allergy", True),
        ("peanut allergy", True),
        ("peanuts", True),
        ("tree nuts", True),
        ("tree-nut", True),
        ("NUTS", True),
        ("chestnuts", True),
        ("coconuts", True),
        ("butternut", True),
        ("doughnuts", True),
        ("donuts", True),
        ("nutmeg", True),
        ("用户对花生过敏。", True),
        ("我不能吃花生。", True),
        ("allergic to milk", True),
        ("food allergies", True),
        ("vegan diet", True),
        ("lactose intolerance", True),
        ("gluten-free diet", True),
        ("Project build must finish in 30 minutes.", False),
        ("Deployment deadline is 20 minutes.", False),
        ("The dietary_version identifier must remain stable.", False),
        ("Use the allergenicity_score column for the model output.", False),
    ],
)
def test_a02_dietary_text_evidence(world, raw, relevant):
    from khoj.processor.memory.retrieval import structured_candidates

    w = world
    saved = memory(w, agent=w.a, raw=raw, memory_type="constraint")
    base = authorized_memory_queryset(user=w.u, agent=w.a, now=NOW)
    hits = structured_candidates(
        base,
        base,
        plan=MemoryQueryPlan(
            query="推荐早餐", required_slots=("dietary_constraints",), include_global_constraints=True
        ),
        max_results=4,
    )
    assert [h.memory_id for h in hits] == ([saved.pk] if relevant else [])


def test_a02_project_constraints_remain_available_and_quotas_hold(world):
    w = world
    topic = MemoryTopicAdapters.ensure_topic_path(w.u, "Project", w.a)
    saved = [
        memory(w, agent=w.a, raw=f"Project build must finish in {n} minutes.", memory_type="constraint", importance=1.0)
        for n in [10, 20, 30, 40, 50]
    ]
    for item in saved:
        MemoryTopicAdapters.link_memory_topics(w.u, item.pk, [topic.pk], w.a)
    result = retrieve(
        w,
        agent=w.a,
        plan=MemoryQueryPlan(
            query="继续项目部署工作。",
            required_slots=("constraints",),
            preferred_types=("constraint",),
            include_global_constraints=True,
        ),
        routing=TopicRoutingResult(selected_topic_ids=(topic.pk,), fallback_needed=False),
        final_top_k=2,
    )
    assert dict(result.source_counts)["structured"] == 4
    assert len(result.hits) == len({h.memory_id for h in result.hits}) == 2
    assert all("structured" in dict(h.source_ranks) and "dense" in dict(h.source_ranks) for h in result.hits)
    assert (
        UserMemory.objects.filter(
            pk__in=[m.pk for m in saved], status="active", memory_type="constraint", importance=1.0
        ).count()
        == 5
    )


@pytest.mark.parametrize("reason", ["unresolved", "ambiguous", "arbitrary_alternative"])
def test_a01_uncertain_or_arbitrary_alternatives_do_not_expand_search(world, reason):
    plan = MemoryQueryPlan(
        query="继续刚才的工作",
        explicit_entities=("RRF",),
        retrieval_queries=("继续刚才的工作", "RRF" if reason != "arbitrary_alternative" else "invented RRF rewrite"),
        unresolved_references=("刚才的",) if reason == "unresolved" else (),
    )
    routing = TopicRoutingResult(ambiguous_topic_paths=("One", "Two") if reason == "ambiguous" else ())
    retrieve(world, plan=plan, routing=routing)
    assert world.calls == ["继续刚才的工作"]
