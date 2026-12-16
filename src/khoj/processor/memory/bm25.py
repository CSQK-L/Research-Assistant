"""UserMemory lexical candidates with bound literal text and no parser DSL."""

import re

from django.core.management.base import CommandError
from django.db import DatabaseError, connections, transaction
from django.db.models import BooleanField, FloatField, Func, Value

from khoj.database.management.commands.setup_memory_bm25_index import index_status, inspect_database

from .contracts import MemoryHit


class MemoryBM25Unavailable(RuntimeError):
    """Missing/incompatible extension or index; never substitute another scorer."""


class MatchAny(Func):
    template = "(%(expressions)s)"
    arg_joiner = " ||| "
    arity = 2
    output_field = BooleanField()


def bm25_candidates(queryset, *, query: str, max_results: int, query_chars: int = 4000) -> tuple[MemoryHit, ...]:
    if type(max_results) is not int or not 0 <= max_results <= 100000:
        raise ValueError("max_results must be a bounded non-negative integer")
    if not isinstance(query, str):
        raise ValueError("query must be text")
    if type(query_chars) is not int or not 0 < query_chars <= 100000:
        raise ValueError("query_chars must be a bounded positive integer")
    query = query[:query_chars].replace("\x00", " ").strip()
    if not query or max_results == 0:
        return ()
    try:
        # A failed SQL statement must not leave the caller's transaction aborted.
        with transaction.atomic(using=queryset.db):
            env = inspect_database(connections[queryset.db])
            if not re.fullmatch(r"0\.26\.\d+", env.extensions.get("pg_search", "")) or index_status(env)[0] != "ready":
                raise MemoryBM25Unavailable("Memory BM25 requires pg_search 0.26.x and the managed v1 index")
            rows = (
                queryset.filter(MatchAny("raw", Value(query)))
                .annotate(bm25_score=Func("pk", function="pdb.score", output_field=FloatField()))
                .order_by("-bm25_score", "pk")
                .values_list("pk", "bm25_score")[:max_results]
            )
            return tuple(MemoryHit(pk, "bm25", rank, float(score)) for rank, (pk, score) in enumerate(rows, 1))
    except (DatabaseError, CommandError) as error:
        raise MemoryBM25Unavailable(f"Memory BM25 unavailable ({type(error).__name__})") from error


def search_memory_with_bm25(
    *, query: str, user, agent, topic_ids=None, max_results: int = 20, now=None
) -> tuple[MemoryHit, ...]:
    """Strict standalone interface. Retriever owns the explicit degradation policy.

    None means global authorized scope; an empty topic list matches nothing.
    Must be called on an ORM thread, or via sync_to_async(thread_sensitive=True).
    """
    from django.utils import timezone

    from .retrieval import authorized_memory_queryset, scoped_memory_queryset

    queryset = authorized_memory_queryset(user=user, agent=agent, now=now or timezone.now())
    if topic_ids is not None:
        queryset = scoped_memory_queryset(queryset, user=user, agent=agent, topic_ids=topic_ids)
    return bm25_candidates(queryset, query=query, max_results=max_results)
