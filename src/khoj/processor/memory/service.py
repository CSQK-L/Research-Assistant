"""One planned topic recall, with an explicit legacy/topic Chat boundary."""

import logging

from django.db import DatabaseError

from khoj.database.adapters import ConversationAdapters, UserMemoryAdapters

from .config import MemoryConfig, load_memory_config
from .context_builder import MemoryContextBuilder
from .contracts import MemoryContext, MemoryPipeline
from .contracts import MemoryReranker as RerankerMode
from .coverage import CoverageChecker
from .prompt import MemoryPrompt
from .query_analyzer import MemoryQueryAnalyzer
from .reranker import MemoryReranker
from .retrieval import MemoryRetriever
from .topic_router import MemoryTopicRouter

logger = logging.getLogger(__name__)


class MemoryService:
    def __init__(self, config: MemoryConfig | None = None):
        self.config = config or load_memory_config()

    async def retrieve_context(self, *, user, agent, query, chat_history) -> MemoryContext:
        if not await ConversationAdapters.ais_memory_enabled(user):
            return MemoryContext()
        config = self.config
        if config.reranker != RerankerMode.RULES:
            raise NotImplementedError("Only rule memory reranking is implemented")
        plan = await MemoryQueryAnalyzer().analyze(
            query=query, chat_history=chat_history, user=user, agent=agent, config=config
        )
        routing = await MemoryTopicRouter().route(plan=plan, user=user, agent=agent, config=config)
        retrieved = await MemoryRetriever(config).retrieve(user=user, agent=agent, plan=plan, routing_result=routing)
        ranked = MemoryReranker(config).rerank(plan, retrieved, routing)
        # Candidate check is diagnostic; builder rechecks only retained evidence.
        CoverageChecker().check(plan, ranked.memories)
        return MemoryContextBuilder(config).build(plan, ranked)


async def retrieve_chat_memories(*, user, agent, query, chat_history):
    """Legacy quotas/order/ACL remain owned by the original adapters.

    Database failure in permissive topic mode produces explicit empty degradation,
    never a second legacy recall. Strict mode propagates the failure.
    """
    if not await ConversationAdapters.ais_memory_enabled(user):
        return []
    config = load_memory_config()
    if config.pipeline == MemoryPipeline.LEGACY:
        recent = await UserMemoryAdapters.pull_memories(user=user, agent=agent)
        relevant = await UserMemoryAdapters.search_memories(query=query, user=user, agent=agent)
        return list({m.id: m for m in recent + relevant}.values())
    try:
        context = await MemoryService(config).retrieve_context(
            user=user, agent=agent, query=query, chat_history=chat_history
        )
    except DatabaseError:
        if config.index_strict:
            raise
        logger.warning("memory_topic_failure=database_unavailable")
        context = MemoryContext(degraded_sources=("topic_database",))
    return MemoryPrompt(context)
