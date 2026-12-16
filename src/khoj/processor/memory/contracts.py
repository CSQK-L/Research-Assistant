"""Pure configuration contracts: no Django, database or provider imports."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Literal
from uuid import UUID

if TYPE_CHECKING:
    from khoj.database.models import UserMemory


class MemoryPipeline(str, Enum):
    LEGACY = "legacy"
    TOPIC = "topic"


class MemoryRetrievalMode(str, Enum):
    VECTOR = "vector"
    BM25 = "bm25"
    HYBRID = "hybrid"


class MemoryReranker(str, Enum):
    RULES = "rules"
    MODEL = "model"


# These values match UserMemory.MemoryType without importing Django into planning.

MemoryType = Literal["core_profile", "constraint", "active_task", "episodic", "unclassified"]
TaskKind = Literal[
    "fact_lookup", "task_continuation", "summarization", "recommendation", "comparison", "smalltalk", "unknown"
]


@dataclass(frozen=True)
class MemoryQueryPlan:
    """Retrieval intent only: neither topics nor needed facts are confirmed here."""

    query: str
    candidate_topic_paths: tuple[str, ...] = ()
    preferred_types: tuple[MemoryType, ...] = ()
    required_slots: tuple[str, ...] = ()
    include_global_constraints: bool = False
    token_budget: int = 2048
    task_kind: TaskKind = "unknown"
    explicit_entities: tuple[str, ...] = ()
    topic_hints: tuple[str, ...] = ()
    retrieval_queries: tuple[str, ...] = ()
    unresolved_references: tuple[str, ...] = ()
    analysis_source: Literal["rules", "llm", "rules_fallback"] = "rules"
    confidence: float | None = None
    time_expressions: tuple[str, ...] = ()
    time_start: datetime | None = None
    time_end: datetime | None = None


@dataclass(frozen=True)
class TopicRoutingResult:
    """Authorized candidates, never a claim of memory or answer coverage."""

    selected_topic_ids: tuple[int, ...] = ()
    selected_topic_paths: tuple[str, ...] = ()
    fallback_needed: bool = True
    matched_by: tuple[str, ...] = ()
    degraded_reason: str | None = None
    ambiguous_topic_paths: tuple[str, ...] = ()
    parent_topic_ids: tuple[int, ...] = ()
    coverage_unknown: bool = True


@dataclass(frozen=True)
class MemoryHit:
    """An ID-only candidate, with 1-based per-source and final ranks.

    Current UserMemory PKs are integers; UUID is supported for pure fusion.
    Raw scores are diagnostic only. Fused scores always use source ranks.
    """

    memory_id: int | UUID
    source: str
    rank: int
    score: float | None = None
    source_ranks: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class MemoryRetrievalResult:
    hits: tuple[MemoryHit, ...] = ()
    memories: tuple["UserMemory", ...] = ()
    requested_mode: str = "vector"
    actual_mode: str = "vector"
    degraded_sources: tuple[str, ...] = ()
    source_counts: tuple[tuple[str, int], ...] = ()
    fallback_used: bool = False
    filtered_count: int = 0
    retrieval_latency_ms: float = 0


@dataclass(frozen=True)
class RankedMemory:
    """Detached text snapshot of a legal PR-3 hit; never lazily loads the ORM."""

    memory_id: int | UUID
    text: str
    memory_type: MemoryType
    hit: MemoryHit
    score_components: tuple[tuple[str, float], ...] = ()
    topic_ids: tuple[int, ...] = ()
    conflict_memory_ids: tuple[int | UUID, ...] = ()


@dataclass(frozen=True)
class MemoryRerankResult:
    memories: tuple[RankedMemory, ...] = ()
    degraded_sources: tuple[str, ...] = ()
    duplicate_memory_ids: tuple[int | UUID, ...] = ()

    @property
    def ranked_memory_ids(self) -> tuple[int | UUID, ...]:
        return tuple(m.memory_id for m in self.memories)


@dataclass(frozen=True)
class SlotCoverage:
    slot: str
    status: Literal["covered", "missing", "unknown"]
    evidence_memory_ids: tuple[int | UUID, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class CoverageReport:
    slots: tuple[SlotCoverage, ...] = ()


@dataclass(frozen=True)
class MemoryContext:
    """PR-5 must inject rendered_text as data, never rebuild from ORM raw.

    token_count covers the ENTIRE rendered_text, including its data envelope.
    Message-role framing and the rest of the prompt remain PR-5's responsibility.
    """

    memories: tuple[RankedMemory, ...] = ()
    covered_slots: tuple[str, ...] = ()
    missing_slots: tuple[str, ...] = ()
    token_count: int = 0
    degraded_sources: tuple[str, ...] = ()
    rendered_text: str = ""
    unknown_slots: tuple[str, ...] = ()
    slot_evidence: tuple[SlotCoverage, ...] = ()
    token_count_is_estimate: bool = True
    tokenizer_name: str = "utf8-byte-estimate"
