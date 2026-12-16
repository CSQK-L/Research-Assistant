"""Resolve untrusted topic hints to bounded, authorized Topic Index metadata."""

import logging
import time
import unicodedata
from collections import defaultdict
from typing import Any

from asgiref.sync import sync_to_async

from .config import MemoryConfig, load_memory_config
from .contracts import MemoryQueryPlan, TopicRoutingResult
from .normalization import normalize_topic_path
from .query_analyzer import evidence_contains

logger = logging.getLogger(__name__)


class MemoryTopicRouter:
    """Metadata only; ambiguity and missing index coverage remain explicit.

    max_depth counts root as level one, as in PR-1. Parent expansion does not
    expand siblings. Summary descendant traversal is breadth first and bounded.
    """

    async def route(
        self, *, plan: MemoryQueryPlan, user: Any, agent: Any = None, config: MemoryConfig | None = None
    ) -> TopicRoutingResult:
        return await sync_to_async(self.route_sync, thread_sensitive=True)(
            plan=plan, user=user, agent=agent, config=config or load_memory_config()
        )

    def route_sync(
        self, *, plan: MemoryQueryPlan, user: Any, agent: Any = None, config: MemoryConfig | None = None
    ) -> TopicRoutingResult:
        from khoj.database.adapters.memory import MemoryTopicAdapters

        config = config or load_memory_config()
        started = time.monotonic()
        selected: dict[int, Any] = {}
        methods: dict[int, str] = {}
        ambiguous: list[str] = []
        parents: list[int] = []
        truncated = False

        def add(topic: Any, method: str) -> None:
            nonlocal truncated
            if topic.canonical_path.count("/") + 1 > config.router_max_depth:
                truncated = True
            elif topic.pk not in selected:
                if len(selected) >= config.router_max_topics:
                    truncated = True
                else:
                    selected[topic.pk] = topic
                    methods[topic.pk] = method

        paths = []
        for path in plan.candidate_topic_paths[:16]:
            try:
                paths.append("/".join(normalize_topic_path(path)).casefold())
            except ValueError:
                continue
        exact = MemoryTopicAdapters.match_routing_topics(
            user, agent, paths=paths, exact=True, limit=config.router_max_topics + 1
        )
        truncated |= len(exact) > config.router_max_topics
        for topic in exact:
            add(topic, "path")
        exact_groups: dict[str, list[Any]] = defaultdict(list)
        for topic in exact:
            exact_groups[topic.canonical_path].append(topic)
        for path, group in exact_groups.items():
            if len(group) > 1:
                ambiguous.append(path)

        # Exact paths suppress their own redundant components, not independent hints.
        hints = tuple(dict.fromkeys((*plan.topic_hints[:16], *plan.explicit_entities[:16])))
        covered = {component for t in exact for component in t.canonical_path.split("/")}
        hints = tuple(h for h in hints if h.casefold() not in covered)
        evidence = unicodedata.normalize(
            "NFKC",
            "\n".join(([plan.query[: config.analyzer_query_chars]] if not exact else []) + [h[:602] for h in hints]),
        ).casefold()
        candidates = MemoryTopicAdapters.match_routing_topics(
            user, agent, text=evidence, limit=config.router_max_alias_candidates + 1
        )
        truncated |= len(candidates) > config.router_max_alias_candidates
        groups: dict[str, dict[int, tuple[Any, str]]] = defaultdict(dict)
        for topic in candidates[: config.router_max_alias_candidates]:
            if evidence_contains(evidence, topic.normalized_name):
                groups[topic.normalized_name][topic.pk] = (topic, "name")
            for alias in topic.aliases:
                if isinstance(alias, str) and evidence_contains(evidence, alias):
                    key = unicodedata.normalize("NFKC", alias).strip().casefold()
                    groups[key].setdefault(topic.pk, (topic, "alias"))
        for hint, matches in sorted(groups.items()):
            group = list(matches.values())
            # Strong explicit project evidence can disambiguate a leaf name.
            narrowed = [
                (t, method)
                for t, method in group
                if any(
                    evidence_contains("/".join(t.canonical_path.split("/")[:-1]), e)
                    for e in plan.explicit_entities[:16]
                    if e.casefold() != hint
                )
            ]
            group = narrowed or group
            if len(group) > 1:
                ambiguous.extend(t.canonical_path for t, _ in group)
            for topic, method in sorted(
                group, key=lambda pair: (pair[1] != "name", pair[0].canonical_path, pair[0].scope_key, pair[0].pk)
            ):
                add(topic, method)

        # Only summaries expand descendants. Recheck scope on each breadth level.
        seeds = list(selected.values())
        if plan.task_kind == "summarization":
            frontier = seeds
            seen = set(selected)
            for _ in range(config.router_max_depth - 1):
                if not frontier:
                    break
                remaining = config.router_max_topics - len(selected)
                relatives = MemoryTopicAdapters.routing_relatives(
                    user, agent, frontier, children=True, limit=remaining + 1
                )
                truncated |= len(relatives) > remaining
                frontier = []
                for topic in relatives:
                    if topic.pk not in seen:
                        seen.add(topic.pk)
                        add(topic, "child")
                        if topic.pk in selected:
                            frontier.append(topic)
                if len(selected) >= config.router_max_topics:
                    break
        frontier = seeds
        for _ in range(min(config.router_max_depth - 1, config.router_max_parents)):
            if not frontier or len(parents) >= config.router_max_parents:
                break
            remaining = min(config.router_max_parents - len(parents), config.router_max_topics - len(selected))
            if remaining <= 0:
                break
            relatives = MemoryTopicAdapters.routing_relatives(
                user, agent, frontier, children=False, limit=remaining + 1
            )
            truncated |= len(relatives) > remaining
            frontier = []
            for topic in relatives[:remaining]:
                if topic.pk not in selected:
                    add(topic, "parent")
                    if topic.pk in selected:
                        parents.append(topic.pk)
                        frontier.append(topic)

        ambiguity = tuple(sorted(set(ambiguous)))
        fallback = not selected or bool(ambiguity) or truncated or bool(plan.unresolved_references)
        reason = (
            "no_topic_match"
            if not selected
            else "ambiguous_topics"
            if ambiguity
            else "routing_limit"
            if truncated
            else "unresolved_references"
            if plan.unresolved_references
            else None
        )
        result = TopicRoutingResult(
            selected_topic_ids=tuple(selected),
            selected_topic_paths=tuple(t.canonical_path for t in selected.values()),
            fallback_needed=fallback,
            matched_by=tuple(methods.values()),
            degraded_reason=reason,
            ambiguous_topic_paths=ambiguity,
            parent_topic_ids=tuple(parents),
        )
        if config.observability:
            logger.info(
                "memory_router_latency_ms=%.2f memory_router_matched_topic_count=%d memory_router_fallback_needed=%s",
                (time.monotonic() - started) * 1000,
                len(selected),
                fallback,
            )
        return result
