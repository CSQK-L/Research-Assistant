"""Conservative bilingual evidence checks over one retrieved batch; no I/O.

Missing means missing HERE, not absent from the user's history. Unknown
includes unsupported semantics, exhaustive claims, and explicit live conflicts.
"""

import re
from collections.abc import Sequence

from .contracts import CoverageReport, MemoryQueryPlan, RankedMemory, SlotCoverage

# Descriptive evidence, not isolated keywords or the memory type alone.
_PATTERNS = {
    "allergy_constraints": r"对[^。！？\n]{1,40}过敏|不能吃(?:花生|坚果|核桃|牛奶)|\ballergic\s+to\s+\w+|\b(?:peanut|nut|milk|food|shellfish|walnut|hazelnut)s?\s+allerg(?:y|ies)\b",
    "dietary_constraints": r"(?:是|吃|坚持)[^。！？\n]{0,6}素食|乳糖不耐|无麸质|\b(?:am|is|strictly)\s+(?:a\s+)?vegan\b|\b(?:vegan|vegetarian|gluten.free)\s+diet\b|\blactose\s+intoleran\w*\b",
    "budget": r"预算[^。！？\n]{0,12}\d+\s*(?:元|块|万元)|\bbudget\b[^.\n]{0,20}(?:[$€£]\s*\d+|\d+\s*(?:USD|CNY|RMB|dollars|yuan)\b)",
    "current_progress": r"(?:目前|当前|进度)[^。！？\n]{1,80}|\bcurrent\s+(?:progress|status)\s*:\s*\S[^\n]*",
    "pending_tasks": r"(?:待办|下一步|尚需|尚未)[^。！？\n]{1,80}|\b(?:pending|next\s+step|todo)\s*:\s*\S[^\n]*",
    "preferences": r"(?:喜欢|偏好|不喜欢)[^。！？\n]{1,40}|\b(?:prefer|like|dislike)s?\s+\w+",
    "profile": r"(?:我|用户)(?:是|叫|住在)[^。！？\n]{1,40}|\b(?:I\s+am|user\s+is|live\s+in)\s+\w+",
}
_RULES = {slot: re.compile(pattern, re.I) for slot, pattern in _PATTERNS.items()}
_UNCERTAIN = re.compile(
    r"[?？]|未知|不确定|是否|尚不清楚|假设|如果|询问|讨论|文章|朋友|例如|"
    r"\b(?:unknown|uncertain|maybe|whether|if|should|could|would|might|may|"
    r"discuss\w*|article|friend|people|someone|example|hypothetic\w*|research)\b",
    re.I,
)
_USER_SUBJECT = re.compile(r"用户|我|\b(?:I|my|user)\b", re.I)
_PERSONAL_SLOTS = {"allergy_constraints", "dietary_constraints", "preferences", "profile"}
_SCOPED_SLOTS = {"current_progress", "pending_tasks", "budget"}
# Scope terms are only a relevance filter, never a new retrieval plan/query.
_SCOPE_STOP = set(
    "current progress status pending tasks task budget my user the a an for of in to what is are how much tell me about please continue project work 用户信息".split()
)


def _contains(text: str, entity: str) -> bool:
    return (
        bool(re.search(r"(?<!\w)" + re.escape(entity) + r"(?!\w)", text, re.I))
        if entity.isascii()
        else entity.casefold() in text.casefold()
    )


def _in_scope(plan: MemoryQueryPlan, memory: RankedMemory) -> bool:
    if memory.topic_ids:
        return True  # already intersected with trusted routing by the reranker
    entities = plan.explicit_entities or tuple(
        word for word in re.findall(r"[A-Za-z][A-Za-z0-9_.-]*", plan.query) if word.casefold() not in _SCOPE_STOP
    )
    return not entities or any(_contains(memory.text, entity) for entity in entities)


_TYPE_SCOPE = {
    "allergy_constraints": {"constraint", "core_profile", "unclassified"},
    "dietary_constraints": {"constraint", "core_profile", "unclassified"},
    "current_progress": {"active_task", "episodic", "unclassified"},
    "pending_tasks": {"active_task", "episodic", "unclassified"},
}


class CoverageChecker:
    def check(self, plan: MemoryQueryPlan, memories: Sequence[RankedMemory]) -> CoverageReport:
        records = []
        for slot in dict.fromkeys(plan.required_slots):
            if slot not in _RULES and slot != "constraints":
                records.append(
                    SlotCoverage(slot, "unknown", reason="No reliable rule or completeness guarantee for this slot")
                )
                continue
            if plan.task_kind == "summarization":
                records.append(
                    SlotCoverage(
                        slot, "unknown", reason="One recall batch cannot establish exhaustive history coverage"
                    )
                )
                continue
            matches = []
            ambiguous = False
            for memory in memories:
                if memory.memory_type not in _TYPE_SCOPE.get(
                    slot, {"constraint", "core_profile", "active_task", "episodic", "unclassified"}
                ):
                    continue
                if slot == "constraints":
                    if memory.memory_type != "constraint":
                        continue
                    subplan = MemoryQueryPlan(
                        query=plan.query,
                        explicit_entities=plan.explicit_entities,
                        required_slots=("allergy_constraints", "dietary_constraints", "budget"),
                    )
                    subreport = self.check(subplan, (memory,))
                    supported = [s for s in subreport.slots if s.evidence_memory_ids]
                    if not supported:
                        continue
                    matches.append(memory.memory_id)
                    ambiguous |= not any(s.status == "covered" for s in supported)
                    continue
                else:
                    matched = _RULES[slot].search(memory.text)
                if not matched:
                    continue
                if slot in _SCOPED_SLOTS and not _in_scope(plan, memory):
                    continue
                matches.append(memory.memory_id)
                # A question/mention is recognizable but cannot establish a
                # user fact. Bare short evidence ("Peanut allergy.") is allowed;
                # longer assertions need an explicit user subject.
                unsupported_subject = (
                    slot in _PERSONAL_SLOTS
                    and not _USER_SUBJECT.search(memory.text)
                    and (matched.start() != 0 or len(memory.text.split()) > 6)
                )
                ambiguous |= (
                    bool(memory.conflict_memory_ids) or bool(_UNCERTAIN.search(memory.text)) or unsupported_subject
                )
            ids = tuple(dict.fromkeys(matches))
            if ambiguous:
                records.append(
                    SlotCoverage(slot, "unknown", ids, "Explicit conflict or uncertain evidence; no fact was resolved")
                )
            elif ids:
                records.append(SlotCoverage(slot, "covered", ids, f"Recognized concrete bilingual evidence for {slot}"))
            else:
                records.append(
                    SlotCoverage(
                        slot,
                        "missing",
                        reason="No recognizable evidence in the inspected batch; history was not searched again",
                    )
                )
        return CoverageReport(tuple(records))
