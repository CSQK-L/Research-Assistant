"""Coverage is evidence in this batch, never proof about all history."""

import pytest

from khoj.processor.memory.contracts import MemoryQueryPlan
from khoj.processor.memory.coverage import CoverageChecker
from tests.test_memory_reranker import memory, rank, retrieval


def check(slot, *memories, **kwargs):
    plan = MemoryQueryPlan("用户信息", required_slots=(slot,), **kwargs)
    return CoverageChecker().check(plan, rank(retrieval(*memories), plan).memories).slots[0]


@pytest.mark.parametrize("text", ["用户对花生过敏。", "I am allergic to peanuts.", "Peanut allergy.", "我不能吃花生。"])
def test_actual_allergy_evidence(text):
    slot = check("allergy_constraints", memory(1, text))
    assert slot.status == "covered"
    assert slot.evidence_memory_ids == (1,)
    assert slot.reason


@pytest.mark.parametrize(
    "text",
    [
        "Project build must finish in 30 minutes.",
        "nutcracker tool",
        "We discussed allergies.",
        "Allergy status unknown.",
    ],
)
def test_type_and_keyword_are_not_facts(text):
    assert check("allergy_constraints", memory(1, text)).status != "covered"


@pytest.mark.parametrize(
    "slot,text,status",
    [
        ("budget", "用户喜欢早餐", "missing"),
        ("budget", "预算 3000 元", "covered"),
        ("dietary_constraints", "用户是素食者。", "covered"),
        ("current_progress", "Khoj current progress: indexing finished.", "covered"),
        ("project_changes", "Khoj added BM25", "unknown"),
        ("completed_work", "Khoj completed PR-1", "unknown"),
        ("arbitrary_slot", "任何内容", "unknown"),
        ("facts", "some fact", "unknown"),
    ],
)
def test_three_states(slot, text, status):
    assert check(slot, memory(1, text, kind="unclassified")).status == status


def test_summary_cannot_claim_exhaustive_coverage():
    assert (
        check("current_progress", memory(1, "Khoj current progress: indexing done."), task_kind="summarization").status
        == "unknown"
    )


def test_no_slots_and_dedup_evidence():
    candidates = rank(retrieval(memory(1), memory(1))).memories
    assert CoverageChecker().check(MemoryQueryPlan("hi"), candidates).slots == ()
    plan = MemoryQueryPlan("hi", required_slots=("allergy_constraints", "allergy_constraints"))
    report = CoverageChecker().check(plan, candidates)
    assert len(report.slots) == 1
    assert report.slots[0].evidence_memory_ids == (1,)
    assert CoverageChecker().check(plan, ()).slots[0].evidence_memory_ids == ()


def test_conflicts_are_unknown_even_if_one_is_missing():
    candidates = rank(retrieval(memory(1, "预算 3000 元"), memory(2, "预算 5000 元", supersedes_id=1))).memories
    plan = MemoryQueryPlan("预算", required_slots=("budget",))
    assert CoverageChecker().check(plan, candidates).slots[0].status == "unknown"
    assert CoverageChecker().check(plan, candidates[:1]).slots[0].status == "unknown"


@pytest.mark.parametrize(
    "slot,text",
    [
        ("allergy_constraints", "Are you allergic to peanuts?"),
        ("dietary_constraints", "Should I try a vegan diet?"),
        ("allergy_constraints", "The article describes people allergic to peanuts."),
        ("allergy_constraints", "医生询问用户对花生过敏吗？"),
        ("dietary_constraints", "A friend is vegan."),
    ],
)
def test_questions_and_other_subjects_are_not_user_facts(slot, text):
    assert check(slot, memory(1, text)).status != "covered"


@pytest.mark.parametrize(
    "slot,text",
    [
        ("current_progress", "OtherProject current progress: indexing finished."),
        ("budget", "OtherProject budget: 3000 USD."),
    ],
)
@pytest.mark.parametrize("explicit", [(), ("Khoj",)])
def test_other_project_cannot_cover_target(slot, text, explicit):
    plan = MemoryQueryPlan("Khoj " + slot.replace("_", " "), explicit_entities=explicit, required_slots=(slot,))
    report = CoverageChecker().check(plan, rank(retrieval(memory(1, text, "unclassified")), plan).memories)
    assert report.slots[0].status != "covered"


def test_known_target_matches_and_legacy_unlinked_stays_usable():
    plan = MemoryQueryPlan(
        "继续 Khoj", task_kind="task_continuation", explicit_entities=("Khoj",), required_slots=("current_progress",)
    )
    report = CoverageChecker().check(
        plan, rank(retrieval(memory(1, "Khoj current progress: indexing done.", "active_task")), plan).memories
    )
    assert report.slots[0].status == "covered"
