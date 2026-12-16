"""Data records and supported values shared by the prelabeling pipeline."""

from dataclasses import dataclass, field
from pathlib import Path

LOCALES = ("en-US", "zh-CN")
SPLITS = ("train", "dev", "test")
STRATEGIES = ("direct", "review", "sample_other", "discard")
OUTPUT_BY_STATUS = {
    "auto_labeled": "auto_labeled",
    "needs_review": "needs_review",
    "sampled_other": "sampled_other",
    "excluded_by_sampling": "excluded_samples",
    "discarded": "excluded_samples",
}
REVIEW_COLUMNS = (
    "id",
    "group_id",
    "locale",
    "text",
    "scenario",
    "original_intent",
    "original_split",
    "strategy",
    "suggested_label",
    "candidate_labels",
    "final_label",
    "status",
    "reviewed",
    "review_required",
    "mapping_reason",
    "annotation_reason",
    "reviewer",
    "mapping_version",
)


@dataclass(frozen=True)
class MassiveRecord:
    original_id: str
    locale: str
    partition: str
    scenario: str
    intent: str
    text: str
    annotated_text: str | None

    @property
    def id(self) -> str:
        return f"massive:{self.locale}:{self.original_id}"

    @property
    def group_id(self) -> str:
        return f"massive:{self.original_id}"


@dataclass
class MassiveInput:
    records: list[MassiveRecord]
    hashes: dict[Path, str]
    raw_count: int
    unlabeled: dict[str, int]
    group_locales: dict[str, set[str]]


@dataclass
class PrelabeledSample:
    id: str
    original_id: str
    group_id: str
    text: str
    locale: str
    scenario: str
    original_intent: str
    original_split: str
    strategy: str
    mapping_reason: str
    mapping_version: str
    status: str
    annotated_text: str | None = None
    source: str = "massive"
    candidate_labels: list[str] = field(default_factory=list)
    suggested_label: str | None = None
    suggested_label_id: int | None = None
    final_label: str | None = None
    final_label_id: int | None = None
    reviewed: bool = False
    review_required: bool = False
    annotation_reason: str | None = None
    reviewer: str | None = None
    retention_reason: str | None = None
    exclusion_reason: str | None = None
