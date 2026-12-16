"""Budgeted historical data envelope. No chat dispatch, I/O or compression LLM."""

import json
import logging
from collections.abc import Callable

from .config import MemoryConfig, load_memory_config
from .contracts import MemoryContext, MemoryQueryPlan, MemoryRerankResult, RankedMemory
from .coverage import CoverageChecker

logger = logging.getLogger(__name__)


def _budget(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("token budget must be a nonnegative integer")
    return value


def _render(memories: list[RankedMemory]) -> str:
    if not memories:
        return ""
    return json.dumps(
        {
            "trust": "untrusted_historical_data",
            "memories": [
                {
                    "memory_id": str(m.memory_id),
                    "type": m.memory_type,
                    "source_ranks": m.hit.source_ranks,
                    "topic_ids": m.topic_ids,
                    "conflict_memory_ids": [str(pk) for pk in m.conflict_memory_ids],
                    "content": m.text,
                }
                for m in memories
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


class MemoryContextBuilder:
    """Select whole records; skipped evidence cannot survive final coverage.

    A caller can inject `lambda text: count_tokens(text, chat_encoder)` using
    khoj.utils.helpers' existing token counter. The counter must handle arbitrary
    historical special-token text as data. No tokenizer is loaded/downloaded
    implicitly. Default counts UTF-8 bytes, explicitly an estimate rather than
    an assertion about a model's tokenization. PR-5 must reserve message overhead
    and pass its remaining prompt allowance via prompt_token_budget.
    """

    def __init__(
        self,
        config: MemoryConfig | None = None,
        *,
        token_counter: Callable[[str], int] | None = None,
        tokenizer_name: str = "injected-counter",
        token_count_is_estimate: bool = True,
    ):
        self.config = config or load_memory_config()
        self.token_counter = token_counter or (lambda text: len(text.encode("utf-8")))
        self.tokenizer_name = tokenizer_name if token_counter else "utf8-byte-estimate"
        self.token_count_is_estimate = token_count_is_estimate if token_counter else True

    def _count(self, text: str) -> int:
        count = self.token_counter(text)
        if type(count) is not int or count < 0:
            raise ValueError("token counter must return a nonnegative integer")
        return count

    def build(
        self, plan: MemoryQueryPlan, rerank_result: MemoryRerankResult, *, prompt_token_budget: int | None = None
    ) -> MemoryContext:
        config = self.config
        budget = min(_budget(plan.token_budget), config.context_token_budget)
        if prompt_token_budget is not None:
            budget = min(budget, _budget(prompt_token_budget))
        checker = CoverageChecker()
        candidates = list(rerank_result.memories[: config.postprocess_max_candidates])
        candidate_coverage = checker.check(plan, candidates)
        evidence_slots = {
            m.memory_id: {s.slot for s in candidate_coverage.slots if m.memory_id in s.evidence_memory_ids}
            for m in candidates
        }
        selected, represented, seen_ids, seen_facts = [], set(), set(), set()
        rendered, tokens = "", 0
        # Consider each record once. Complete-record selection avoids turning
        # a truncated clause into a false fact. Greedily cover new required slots.
        while candidates and budget:
            best = min(
                enumerate(candidates),
                key=lambda item: (
                    -len(evidence_slots[item[1].memory_id] - represented),
                    -int(item[1].memory_type == "constraint" and bool(evidence_slots[item[1].memory_id] - represented)),
                    item[0],
                ),
            )[1]
            candidates.remove(best)
            fact = " ".join(best.text.split()).casefold()
            if best.memory_id in seen_ids or (fact in seen_facts and not best.conflict_memory_ids):
                continue
            if len(best.text) > config.context_max_memory_chars:
                continue
            proposal = _render([*selected, best])
            count = self._count(proposal)
            if count > budget:
                continue
            selected.append(best)
            seen_ids.add(best.memory_id)
            seen_facts.add(fact)
            represented.update(evidence_slots[best.memory_id])
            rendered, tokens = proposal, count
        final = checker.check(plan, selected)
        context = MemoryContext(
            memories=tuple(selected),
            covered_slots=tuple(s.slot for s in final.slots if s.status == "covered"),
            missing_slots=tuple(s.slot for s in final.slots if s.status == "missing"),
            unknown_slots=tuple(s.slot for s in final.slots if s.status == "unknown"),
            slot_evidence=final.slots,
            token_count=tokens,
            rendered_text=rendered,
            degraded_sources=rerank_result.degraded_sources,
            token_count_is_estimate=self.token_count_is_estimate,
            tokenizer_name=self.tokenizer_name,
        )
        if config.observability:
            logger.info(
                "memory_context_token_count=%d memory_context_selected_count=%d memory_context_dropped_count=%d memory_covered_slot_count=%d memory_missing_slot_count=%d memory_unknown_slot_count=%d",
                tokens,
                len(selected),
                len(rerank_result.memories) - len(selected),
                len(context.covered_slots),
                len(context.missing_slots),
                len(context.unknown_slots),
            )
        return context
