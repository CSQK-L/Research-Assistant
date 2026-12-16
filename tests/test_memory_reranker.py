"""Rule ranking must preserve legal IDs and relevant evidence without I/O."""

import math
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from khoj.database.models import UserMemory
from khoj.processor.memory.config import MemoryConfig
from khoj.processor.memory.contracts import MemoryHit, MemoryQueryPlan, MemoryRetrievalResult, TopicRoutingResult
from khoj.processor.memory.reranker import MemoryReranker

NOW = datetime(2026, 10, 31, tzinfo=timezone.utc)


def memory(pk, raw="用户对花生过敏。", kind="constraint", **kwargs):
    return UserMemory(pk=pk, raw=raw, memory_type=kind, created_at=NOW, updated_at=NOW, **kwargs)


def retrieval(*memories, scores=None):
    return MemoryRetrievalResult(
        memories=memories,
        hits=tuple(
            MemoryHit(m.pk, "fused", i + 1, (scores or {}).get(m.pk, 0.02), (("dense", i + 1),))
            for i, m in enumerate(memories)
        ),
        degraded_sources=("bm25",),
    )


def rank(result, plan=None, **kwargs):
    return MemoryReranker().rerank(
        plan or MemoryQueryPlan("早餐", task_kind="recommendation", required_slots=("allergy_constraints",)),
        result,
        now=NOW,
        **kwargs,
    )


def test_empty_single_and_provenance(django_assert_num_queries):
    with django_assert_num_queries(0):
        assert rank(retrieval()).ranked_memory_ids == ()
        out = rank(retrieval(memory(1)))
    assert out.ranked_memory_ids == (1,)
    assert out.memories[0].hit.source_ranks == (("dense", 1),)
    assert out.degraded_sources == ("bm25",)
    assert dict(out.memories[0].score_components)["final_score"] > 0


def test_relevance_beats_importance():
    out = rank(
        retrieval(memory(2, "Project build must finish in 30 minutes.", importance=1), memory(1, importance=0.1))
    )
    assert out.ranked_memory_ids[0] == 1


def test_rrf_normalization_and_stable_ties():
    plan = MemoryQueryPlan("facts")
    result = retrieval(memory(2, "one"), memory(1, "two"), scores={2: 0.01, 1: 0.03})
    assert rank(result, plan).ranked_memory_ids == (1, 2)
    tied = replace(result, hits=tuple(replace(h, score=0.02, rank=1) for h in result.hits))
    assert rank(tied, plan) == rank(tied, plan)
    assert rank(tied, plan).ranked_memory_ids == (1, 2)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -5, None])
def test_invalid_numeric_scores(value):
    result = retrieval(memory(1, importance=value, confidence=value), scores={1: value})
    assert all(math.isfinite(v) for _, v in rank(result).memories[0].score_components)


def test_duplicate_ids_text_and_unhydrated_hits():
    result = retrieval(memory(1), memory(1), memory(2, " 用户对花生过敏。 "), memory(3, "different"))
    result = replace(
        result, hits=result.hits + (MemoryHit(99, "fused", 1),), memories=result.memories + (memory(98, "untrusted"),)
    )
    assert set(rank(result).ranked_memory_ids) == {1, 3}


@pytest.mark.parametrize("kind", ["active_task", "episodic", "core_profile"])
def test_type_specific_age(kind):
    old = memory(1, "Khoj current progress: index built.", kind)
    old.updated_at = NOW - timedelta(days=365)
    recent = memory(2, "Khoj current progress: tests pending.", kind)
    plan = MemoryQueryPlan("Khoj progress", task_kind="task_continuation", preferred_types=("active_task", "episodic"))
    out = rank(retrieval(old, recent), plan)
    components = {m.memory_id: dict(m.score_components) for m in out.memories}
    if kind == "core_profile":
        assert components[1]["temporal_relevance"] == components[2]["temporal_relevance"]
    else:
        assert out.ranked_memory_ids[0] == 2


def test_task_types_and_slot_evidence():
    out = rank(
        retrieval(
            memory(1, "喜欢蓝色", "core_profile"), memory(2, "Khoj current progress: indexing complete.", "active_task")
        ),
        MemoryQueryPlan("Khoj", task_kind="task_continuation", required_slots=("current_progress",)),
    )
    assert out.ranked_memory_ids[0] == 2


def test_authorized_topics_parents_and_diversity():
    result = retrieval(*(memory(i, f"fact {i}", "unclassified") for i in range(1, 5)))
    routing = TopicRoutingResult(selected_topic_ids=(10, 11), parent_topic_ids=(12,))
    out = rank(
        result,
        MemoryQueryPlan("facts"),
        routing_result=routing,
        topic_ids_by_memory={1: (10,), 2: (10,), 3: (11,), 4: (999,)},
    )
    assert out.ranked_memory_ids.index(3) < out.ranked_memory_ids.index(2)
    comps = {m.memory_id: dict(m.score_components) for m in out.memories}
    assert comps[1]["topic_relevance"] > comps[4]["topic_relevance"]
    parent = rank(retrieval(memory(1)), routing_result=routing, topic_ids_by_memory={1: (12,)})
    assert 0 < dict(parent.memories[0].score_components)["topic_relevance"] < comps[1]["topic_relevance"]


def test_live_supersedes_keeps_uncertainty():
    out = rank(
        retrieval(memory(1, "预算 3000 元"), memory(2, "预算 5000 元", supersedes_id=1)),
        MemoryQueryPlan("预算", required_slots=("budget",)),
    )
    assert set(out.ranked_memory_ids) == {1, 2}
    assert all(m.conflict_memory_ids for m in out.memories)


def test_config_bounds_and_environment():
    from khoj.processor.memory.config import load_memory_config

    assert load_memory_config({"KHOJ_MEMORY_CONTEXT_TOKEN_BUDGET": "123"}).context_token_budget == 123
    with pytest.raises(ValueError):
        MemoryConfig(context_token_budget=-1)
    with pytest.raises(ValueError):
        MemoryConfig(rerank_importance_weight=float("nan"))


def test_deferred_body_never_triggers_hydration(django_assert_num_queries):
    deferred = UserMemory.from_db("default", ["id"], [1])
    result = MemoryRetrievalResult(memories=(deferred,), hits=(MemoryHit(1, "fused", 1, 0.02),))
    with django_assert_num_queries(0):
        assert rank(result).memories == ()


def test_postprocess_imports_do_not_load_providers_or_database():
    import subprocess
    import sys

    code = """
import sys
class RejectExternal:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('django', 'khoj.database', 'openai', 'requests', 'httpx', 'transformers')):
            raise AssertionError('Unexpected dependency: ' + fullname)
sys.meta_path.insert(0, RejectExternal())
from khoj.processor.memory.reranker import MemoryReranker
from khoj.processor.memory.coverage import CoverageChecker
from khoj.processor.memory.context_builder import MemoryContextBuilder
from khoj.processor.memory.contracts import MemoryQueryPlan, MemoryRetrievalResult
plan = MemoryQueryPlan('hi')
ranked = MemoryReranker().rerank(plan, MemoryRetrievalResult())
assert not CoverageChecker().check(plan, ranked.memories).slots
assert MemoryContextBuilder().build(plan, ranked).rendered_text == ''
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
