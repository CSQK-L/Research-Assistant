"""Independent, validated environment configuration; no cached user state."""

import math
import os
from dataclasses import dataclass
from typing import Mapping

from .contracts import MemoryPipeline, MemoryReranker, MemoryRetrievalMode


@dataclass(frozen=True)
class MemoryConfig:
    pipeline: MemoryPipeline = MemoryPipeline.LEGACY
    retrieval_mode: MemoryRetrievalMode = MemoryRetrievalMode.VECTOR
    reranker: MemoryReranker = MemoryReranker.RULES
    index_strict: bool = False
    observability: bool = True

    analyzer_mode: str = "hybrid"
    analyzer_history_messages: int = 6
    analyzer_context_chars: int = 4000
    analyzer_query_chars: int = 4000
    analyzer_timeout_seconds: float = 8.0
    analyzer_llm_calls: int = 1
    analyzer_token_budget: int = 2048
    router_max_topics: int = 12
    router_max_depth: int = 3
    router_max_alias_candidates: int = 8
    router_max_parents: int = 3

    dense_top_k: int = 20
    bm25_top_k: int = 20
    structured_top_k: int = 4
    structured_reserved: int = 2
    fallback_top_k: int = 4
    final_top_k: int = 10
    rrf_k: int = 60
    retrieval_query_chars: int = 4000

    # PR-4 weights apply to normalized [0, 1] features only.
    context_token_budget: int = 2048
    context_max_memory_chars: int = 16000
    postprocess_max_candidates: int = 100
    rerank_retrieval_weight: float = 1.0
    rerank_content_weight: float = 2.0
    rerank_slot_weight: float = 4.0
    rerank_topic_weight: float = 0.6
    rerank_type_weight: float = 0.5
    rerank_temporal_weight: float = 0.3
    rerank_importance_weight: float = 0.1
    rerank_confidence_weight: float = 0.1
    rerank_diversity_weight: float = 0.4
    rerank_parent_credit: float = 0.5
    active_task_half_life_days: float = 30.0
    episodic_half_life_days: float = 90.0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            if name.startswith("rerank_") or name.endswith("half_life_days"):
                value = getattr(self, name)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or not 0 <= value <= 1000
                ):
                    raise ValueError(f"{name} must be finite and bounded")
                if name.endswith("half_life_days") and value == 0:
                    raise ValueError(f"{name} must be positive")
        if not 0 <= self.rerank_parent_credit <= 1:
            raise ValueError("rerank_parent_credit must be in [0, 1]")
        for name in ("context_token_budget", "context_max_memory_chars", "postprocess_max_candidates"):
            value = getattr(self, name)
            if type(value) is not int or not 0 < value <= 100000:
                raise ValueError(f"{name} must be a positive bounded integer")
        for name in (
            "dense_top_k",
            "bm25_top_k",
            "structured_top_k",
            "structured_reserved",
            "fallback_top_k",
            "final_top_k",
            "rrf_k",
            "retrieval_query_chars",
        ):
            value = getattr(self, name)
            if type(value) is not int or not 0 < value <= 100000:
                raise ValueError(f"{name} must be a positive bounded integer")
        MemoryRetrievalMode(self.retrieval_mode)
        if self.analyzer_mode not in {"rules", "hybrid"}:
            raise ValueError("KHOJ_MEMORY_ANALYZER_MODE must be rules or hybrid")
        for name in (
            "analyzer_history_messages",
            "analyzer_context_chars",
            "analyzer_query_chars",
            "analyzer_timeout_seconds",
            "analyzer_token_budget",
            "router_max_topics",
            "router_max_depth",
            "router_max_alias_candidates",
        ):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not 0 < value <= 100000:
                raise ValueError(f"{name} must be positive and bounded")
            if name != "analyzer_timeout_seconds" and (not isinstance(value, int) or isinstance(value, bool)):
                raise ValueError(f"{name} must be an integer")
        if self.analyzer_llm_calls not in (0, 1) or not 0 <= self.router_max_parents <= 12:
            raise ValueError("Invalid model or parent expansion budget")

    def require_available_pipeline(self) -> None:
        """Future dispatchers must call this; PR-0 does not change chat dispatch."""
        if self.pipeline != MemoryPipeline.LEGACY:
            raise NotImplementedError("Topic memory pipeline is not implemented; no legacy fallback")


def load_memory_config(environ: Mapping[str, str] | None = None) -> MemoryConfig:
    env = os.environ if environ is None else environ

    def enum_value(name, enum, default):
        try:
            return enum(env.get(name, default).strip().lower())
        except ValueError as error:
            raise ValueError(f"{name} must be one of: {', '.join(v.value for v in enum)}") from error

    def boolean(name, default):
        value = env.get(name, str(default)).strip().lower()
        if value in {"true", "1", "yes", "on"}:
            return True
        if value in {"false", "0", "no", "off"}:
            return False
        raise ValueError(f"{name} must be true/false, 1/0, yes/no or on/off")

    return MemoryConfig(
        pipeline=enum_value("KHOJ_MEMORY_PIPELINE", MemoryPipeline, "legacy"),
        retrieval_mode=enum_value("KHOJ_MEMORY_RETRIEVAL_MODE", MemoryRetrievalMode, "vector"),
        reranker=enum_value("KHOJ_MEMORY_RERANKER", MemoryReranker, "rules"),
        index_strict=boolean("KHOJ_MEMORY_INDEX_STRICT", False),
        observability=boolean("KHOJ_MEMORY_OBSERVABILITY", True),
        analyzer_mode=env.get("KHOJ_MEMORY_ANALYZER_MODE", "hybrid").strip().lower(),
        **{
            name: int(env.get("KHOJ_MEMORY_" + name.upper(), str(default)))
            for name, default in (
                ("context_token_budget", 2048),
                ("context_max_memory_chars", 16000),
                ("postprocess_max_candidates", 100),
                ("dense_top_k", 20),
                ("bm25_top_k", 20),
                ("structured_top_k", 4),
                ("structured_reserved", 2),
                ("fallback_top_k", 4),
                ("final_top_k", 10),
                ("rrf_k", 60),
                ("retrieval_query_chars", 4000),
            )
        },
    )
