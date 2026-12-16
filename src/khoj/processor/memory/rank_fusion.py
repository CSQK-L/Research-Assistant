"""Deterministic rank-only fusion for Memory, independent of Entry contracts."""

import math
from collections.abc import Sequence

from .contracts import MemoryHit


def reciprocal_rank_fusion(
    channels: Sequence[Sequence[MemoryHit]],
    *,
    k: float = 60,
    top_k: int = 10,
    structured_hits: Sequence[MemoryHit] = (),
    structured_reserved: int = 2,
) -> tuple[MemoryHit, ...]:
    """Each list votes once per ID; positions define 1-based ranks.

    Structured candidates retain their order and quota but cast no RRF vote.
    Remaining structured candidates can fill empty space after ranked recall.
    Ties sort by the string representation of the real PK (also supports UUID).
    """
    if isinstance(k, bool) or not isinstance(k, (int, float)) or not math.isfinite(k) or k <= 0:
        raise ValueError("k must be finite and positive")
    for value in (top_k, structured_reserved):
        if type(value) is not int or value < 0:
            raise ValueError("candidate quotas must be non-negative integers")
    scores, evidence = {}, {}
    for channel in channels:
        seen = set()
        for rank, hit in enumerate(channel, 1):
            if hit.memory_id in seen:
                continue
            seen.add(hit.memory_id)
            scores[hit.memory_id] = scores.get(hit.memory_id, 0.0) + 1 / (k + rank)
            evidence.setdefault(hit.memory_id, []).append((hit.source, rank))
    structured = list(dict.fromkeys(h.memory_id for h in structured_hits))
    for rank, pk in enumerate(structured, 1):
        evidence.setdefault(pk, []).append(("structured", rank))
    reserved = structured[: min(structured_reserved, top_k)]
    ranked = sorted(scores, key=lambda pk: (-scores[pk], str(pk)))
    ordered = list(dict.fromkeys([*reserved, *ranked, *structured]))[:top_k]
    return tuple(
        MemoryHit(pk, "fused", rank, scores.get(pk, 0.0), tuple(evidence[pk])) for rank, pk in enumerate(ordered, 1)
    )
