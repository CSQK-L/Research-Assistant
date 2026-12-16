"""Adapters see RetrievalRequest, never MemoryEvalCase or evaluator labels."""

from dataclasses import dataclass
from typing import Protocol

from .datasets import RetrievalRequest


@dataclass(frozen=True)
class MemoryHit:
    memory_id: str
    source_id: str | None
    text: str


@dataclass(frozen=True)
class RetrievalResult:
    hits: list[MemoryHit]
    actual_mode: str
    # Unknown is deliberately not reported as zero.
    model_calls: int | None = None


class MemoryRetrievalBackend(Protocol):
    async def retrieve(self, request: RetrievalRequest, *, top_k: int) -> RetrievalResult: ...


class LegacyMemoryBackend:
    """api_chat recent + vector + insertion-order dedup, then eval top-k cap.

    UserMemory does not use KHOJ_RETRIEVAL_MODE: BM25/hybrid affect documents.
    Dedicated per-corpus users avoid default-agent cross-agent scope widening.
    """

    def __init__(self, user, source_mapping, *, adapters=None):
        if adapters is None:
            from khoj.database.adapters import UserMemoryAdapters

            adapters = UserMemoryAdapters
        self.user = user
        self.source_mapping = source_mapping
        self.adapters = adapters

    async def retrieve(self, request, *, top_k):
        if top_k <= 0:
            raise ValueError("top_k must be positive")
        recent = await self.adapters.pull_memories(user=self.user, limit=10, window=7)
        relevant = await self.adapters.search_memories(query=request.query, user=self.user, limit=top_k)
        memories = list({m.id: m for m in recent + relevant}.values())
        if any(m.id not in self.source_mapping for m in memories):
            raise ValueError("Retrieved memory outside the prepared evaluation corpus")
        hits = [MemoryHit(str(m.id), self.source_mapping[m.id], m.raw) for m in memories[:top_k]]
        return RetrievalResult(hits, "recent+vector")


class TopicMemoryBackend:
    """Replace this adapter once MemoryService has an actual supported contract.

    Both variants must ingest the SAME corpus via ingest_history, enforce user
    scope and return ordered MemoryHit objects with reliable provenance.
    topic_no_index must disable the real topic index in the future service.
    """

    def __init__(self, variant="topic"):
        raise NotImplementedError(f"{variant}: MemoryService is not integrated; no Legacy fallback")
