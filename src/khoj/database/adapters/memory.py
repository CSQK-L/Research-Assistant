"""Atomic metadata operations, independent of legacy retrieval and document RAG."""

import hashlib
from collections.abc import Sequence

from asgiref.sync import async_to_sync, sync_to_async
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import QuerySet

from khoj.database.adapters import AgentAdapters, ConversationAdapters, UserMemoryAdapters
from khoj.database.models import Agent, KhojUser, MemoryTopic, MemoryTopicLink, UserMemory
from khoj.database.models.memory import memory_agent_scope
from khoj.processor.memory.normalization import normalize_topic_name, normalize_topic_path

TOPIC_INDEX_VERSION = 1


def memory_content_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class MemoryTopicAdapters:
    @staticmethod
    def _scope(user: KhojUser, agent: Agent | None) -> tuple[str, Agent | None]:
        if not user.pk or not KhojUser.objects.filter(pk=user.pk).exists():
            raise PermissionDenied("A persisted user is required")
        if agent is not None and agent.pk is None:
            raise PermissionDenied("A persisted agent is required; only None selects the default scope")
        try:
            scope, actual = memory_agent_scope(agent.pk if agent else None)
        except Agent.DoesNotExist as error:
            raise PermissionDenied("Agent does not exist") from error
        if actual and not AgentAdapters.is_agent_accessible(actual, user):
            raise PermissionDenied("Agent is not accessible")
        return scope, actual

    @staticmethod
    def _memory(user: KhojUser, memory_id: int, agent: Agent | None = None, *, lock=False) -> UserMemory:
        scope, actual = MemoryTopicAdapters._scope(user, agent)
        queryset = UserMemory.objects.select_for_update() if lock else UserMemory.objects
        memory = queryset.filter(pk=memory_id, user_id=user.pk).first()
        # A default reader can access all agents for this user, but never another user.
        if memory is None or (actual and memory_agent_scope(memory.agent_id)[0] != scope):
            raise PermissionDenied("Memory is outside the requested user/agent scope")
        return memory

    @staticmethod
    def list_topics(user: KhojUser, agent: Agent | None = None) -> list[MemoryTopic]:
        scope, actual = MemoryTopicAdapters._scope(user, agent)
        queryset = MemoryTopic.objects.filter(user_id=user.pk)
        if actual:
            queryset = queryset.filter(agent_id=actual.pk, scope_key=scope)
        return list(queryset.order_by("canonical_path", "id"))

    @staticmethod
    def _topic(user: KhojUser, topic_id: int, agent: Agent | None = None) -> MemoryTopic:
        scope, actual = MemoryTopicAdapters._scope(user, agent)
        queryset = MemoryTopic.objects.filter(user_id=user.pk, pk=topic_id)
        if actual:
            queryset = queryset.filter(agent_id=actual.pk, scope_key=scope)
        topic = queryset.first()
        if topic is None:
            raise PermissionDenied("Topic is outside the requested user/agent scope")
        return topic

    @staticmethod
    def get_topic_children(user: KhojUser, topic_id: int, agent: Agent | None = None) -> list[MemoryTopic]:
        parent = MemoryTopicAdapters._topic(user, topic_id, agent)
        return list(
            MemoryTopic.objects.filter(
                parent=parent, user_id=user.pk, agent_id=parent.agent_id, scope_key=parent.scope_key
            ).order_by("canonical_path", "id")
        )

    @staticmethod
    @transaction.atomic
    def ensure_topic_path(user: KhojUser, path: str, agent: Agent | None = None) -> MemoryTopic:
        names = normalize_topic_path(path)
        scope, actual = MemoryTopicAdapters._scope(user, agent)
        # Serialize path creation for one user. Unique constraints remain the
        # final protection for concurrent writers not using this adapter.
        KhojUser.objects.select_for_update().get(pk=user.pk)
        parent = None
        canonical = []
        for name in names:
            canonical.append(normalize_topic_name(name)[1])
            topic, _ = MemoryTopic.objects.get_or_create(
                user_id=user.pk,
                scope_key=scope,
                canonical_path="/".join(canonical),
                defaults={"agent": actual, "parent": parent, "name": name},
            )
            # Never trust a denormalized scope string or an existing wrong parent.
            if topic.agent_id != (actual.pk if actual else None) or topic.parent_id != (parent.pk if parent else None):
                raise PermissionDenied("Stored topic hierarchy has incompatible ownership")
            parent = topic
        return parent

    @staticmethod
    @transaction.atomic
    def link_memory_topics(
        user: KhojUser,
        memory_id: int,
        topic_ids: Sequence[int],
        agent: Agent | None = None,
        *,
        tag_source: str = MemoryTopicLink.TagSource.EXPLICIT,
    ) -> list[MemoryTopicLink]:
        memory = MemoryTopicAdapters._memory(user, memory_id, agent, lock=True)
        links = []
        for topic_id in dict.fromkeys(topic_ids):
            topic = MemoryTopicAdapters._topic(user, topic_id, agent)
            # clean() independently reloads memory/topic and checks exact stored
            # user/agent ownership. Default-reader visibility is NOT link authority.
            candidate = MemoryTopicLink(memory=memory, topic=topic, tag_source=tag_source)
            candidate.full_clean(validate_unique=False, validate_constraints=False)
            link, _ = MemoryTopicLink.objects.get_or_create(
                memory=memory, topic=topic, defaults={"tag_source": tag_source}
            )
            links.append(link)
        if links:
            UserMemory.objects.filter(pk=memory.pk).update(
                index_version=TOPIC_INDEX_VERSION, content_hash=memory_content_hash(memory.raw)
            )
        return links

    @staticmethod
    def get_memory_topics(user: KhojUser, memory_id: int, agent: Agent | None = None) -> list[MemoryTopic]:
        memory = MemoryTopicAdapters._memory(user, memory_id, agent)
        scope, actual = memory_agent_scope(memory.agent_id)
        return list(
            MemoryTopic.objects.filter(
                memory_links__memory=memory, user_id=user.pk, scope_key=scope, agent_id=actual.pk if actual else None
            ).order_by("canonical_path", "id")
        )

    @staticmethod
    async def save_memory_with_topics(
        user: KhojUser, memory: str, agent: Agent | None = None, topic_paths: Sequence[str] | None = None
    ) -> UserMemory:
        """Opt-in API: original save_memory and its callers remain untouched."""
        if isinstance(topic_paths, str):
            raise ValueError("topic_paths must be a sequence of paths, not a string")
        paths = tuple(dict.fromkeys(topic_paths or ()))
        for path in paths:
            normalize_topic_path(path)
        return await sync_to_async(MemoryTopicAdapters._save_with_topics, thread_sensitive=True)(
            user, memory, agent, paths
        )

    @staticmethod
    @transaction.atomic
    def _save_with_topics(user, raw, agent, paths):
        MemoryTopicAdapters._scope(user, agent)
        if not ConversationAdapters.is_memory_enabled(user):
            raise PermissionDenied("Memory is disabled for this user")

        async def legacy_save():
            return await UserMemoryAdapters.save_memory(user=user, memory=raw, agent=agent)

        # Retains the exact existing embedding generator and default-agent rule.
        memory = async_to_sync(legacy_save)()
        memory.content_hash = memory_content_hash(memory.raw)
        memory.full_clean(exclude=["embeddings"])
        UserMemory.objects.filter(pk=memory.pk).update(content_hash=memory.content_hash)
        topics = [MemoryTopicAdapters.ensure_topic_path(user, path, agent) for path in paths]
        if topics:
            MemoryTopicAdapters.link_memory_topics(user, memory.pk, [t.pk for t in topics], agent)
        memory.refresh_from_db()
        return memory

    @staticmethod
    def _routing_queryset(user: KhojUser, agent: Agent | None = None) -> QuerySet[MemoryTopic]:
        """Reuse PR-1 trusted scope, projecting only the routing metadata."""
        scope, actual = MemoryTopicAdapters._scope(user, agent)
        queryset = MemoryTopic.objects.filter(user_id=user.pk, status=MemoryTopic.Status.ACTIVE)
        if actual:
            queryset = queryset.filter(agent_id=actual.pk, scope_key=scope)
        return queryset.only(
            "id", "agent_id", "scope_key", "parent_id", "name", "normalized_name", "canonical_path", "aliases"
        ).order_by("canonical_path", "scope_key", "id")

    @staticmethod
    def match_routing_topics(
        user: KhojUser,
        agent: Agent | None,
        *,
        paths: Sequence[str] = (),
        text: str = "",
        limit: int = 12,
        exact: bool = False,
    ) -> list[MemoryTopic]:
        """Bounded metadata matching, no UserMemory/TopicLink joins or body reads.

        PostgreSQL filters possible names/aliases; the router validates word boundaries.
        Paths are already normalized by the router. SQL values are always bound parameters.
        """
        from django.db.models import BooleanField
        from django.db.models.expressions import RawSQL

        queryset = MemoryTopicAdapters._routing_queryset(user, agent)
        if exact:
            queryset = queryset.filter(canonical_path__in=paths)
        else:
            # Boundary filtering must happen BEFORE LIMIT, otherwise short false
            # positives can hide the actual topic. Escape stored names as regex
            # literals and bind all user data and escape patterns as parameters.
            def literal_match(expression: str) -> str:
                return (
                    "(%s ~ (CASE WHEN left(" + expression + ",1) ~ '[a-z0-9]' "
                    "THEN '(^|[^a-z0-9_])' ELSE '' END || "
                    "regexp_replace(" + expression + ", %s, %s, 'g') || "
                    "CASE WHEN right(" + expression + ",1) ~ '[a-z0-9]' "
                    "THEN '($|[^a-z0-9_])' ELSE '' END))"
                )

            name_sql = literal_match("normalized_name")
            alias_expression = "lower(normalize(btrim(a.value), NFKC))"
            alias_sql = literal_match(alias_expression)
            params = (text, r"([^[:alnum:]_])", r"\\\1")
            queryset = queryset.alias(
                routing_match=RawSQL(
                    name_sql + " OR EXISTS (SELECT 1 FROM jsonb_array_elements_text(aliases) AS a(value) "
                    "WHERE length(btrim(a.value)) > 0 AND " + alias_sql + ")",
                    (*params, *params),
                    output_field=BooleanField(),
                )
            ).filter(routing_match=True)
        return list(queryset[:limit])

    @staticmethod
    def routing_relatives(
        user: KhojUser, agent: Agent | None, topics: Sequence[MemoryTopic], *, children: bool, limit: int
    ) -> list[MemoryTopic]:
        """Every expansion rechecks caller scope and exact stored parent ownership."""
        from django.db.models import Q

        queryset = MemoryTopicAdapters._routing_queryset(user, agent)
        condition = Q(pk__in=[])
        for topic in topics:
            identity = {"parent_id": topic.pk} if children else {"pk": topic.parent_id}
            condition |= Q(**identity, agent_id=topic.agent_id, scope_key=topic.scope_key)
        return list(queryset.filter(condition)[:limit])
