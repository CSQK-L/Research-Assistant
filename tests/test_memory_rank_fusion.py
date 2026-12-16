"""Memory rank fusion must remain independent of Django and Entry IDs."""

from uuid import UUID

import pytest

from khoj.processor.memory.contracts import MemoryHit
from khoj.processor.memory.rank_fusion import reciprocal_rank_fusion


def hits(ids, source):
    return [MemoryHit(memory_id=pk, source=source, rank=i, score=999 - i) for i, pk in enumerate(ids, 1)]


def test_rank_only_dedup_and_evidence():
    result = reciprocal_rank_fusion([hits([1, 2, 3], "dense"), hits([2, 4, 1], "bm25")])
    assert [h.memory_id for h in result] == [2, 1, 4, 3]
    assert result[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert result[1].score == pytest.approx(1 / 61 + 1 / 63)
    assert result[0].source_ranks == (("dense", 2), ("bm25", 1))
    assert [h.rank for h in result] == [1, 2, 3, 4]


def test_uuid_ties_single_empty_and_truncation():
    a, b = UUID(int=1), UUID(int=2)
    assert reciprocal_rank_fusion([]) == ()
    assert [h.memory_id for h in reciprocal_rank_fusion([hits([b, a], "dense")], top_k=1)] == [b]
    assert [h.memory_id for h in reciprocal_rank_fusion([hits([b], "dense"), hits([a], "bm25")])] == [a, b]


def test_duplicate_in_branch_votes_once_and_structured_reservation():
    result = reciprocal_rank_fusion(
        [hits([1, 1, 2, 3, 4, 5], "dense"), hits([2, 1], "bm25")],
        structured_hits=hits([9, 1], "structured"),
        structured_reserved=2,
        top_k=3,
    )
    assert [h.memory_id for h in result] == [9, 1, 2]
    assert result[1].score == pytest.approx(1 / 61 + 1 / 62)
    assert ("structured", 2) in result[1].source_ranks
    assert len({h.memory_id for h in result}) == 3


@pytest.mark.parametrize("kwargs", [{"k": 0}, {"k": float("nan")}, {"top_k": -1}, {"top_k": True}])
def test_invalid_parameters(kwargs):
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([], **kwargs)
