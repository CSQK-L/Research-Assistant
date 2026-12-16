"""Bounded, source-grounded proposals; model output is never a DB command."""

import asyncio
import json
import re
import unicodedata
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .contracts import MemoryType
from .normalization import normalize_topic_path


class ExtractionFailure(ValueError):
    """A sanitized permanent failure code (no source/model response body)."""


def canonical_fact(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\b(?:i am|i\u0027m|user is)\b", "useris", text)
    text = text.replace("用户的", "我的").replace("用户", "我")
    text = text.replace("memory 系统", "记忆系统").replace("memory系统", "记忆系统").replace("记忆功能", "记忆系统")
    text = text.replace("的记忆系统", "记忆系统")
    return re.sub(r"[\s。.!！,，；;：:]+", "", text)


class ExtractedMemoryFact(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fact: Annotated[str, Field(min_length=1, max_length=1000)]
    memory_type: MemoryType
    topic_paths: Annotated[list[str], Field(max_length=3)]
    source_turn_id: Annotated[str, Field(min_length=1, max_length=200)]
    evidence_text: Annotated[str, Field(min_length=1, max_length=1000)]
    is_explicit_user_fact: bool
    operation_hint: Literal["create", "correct", "retract"] = "create"
    confidence: Annotated[float, Field(ge=0, le=1)] = 1.0
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    expires_at: datetime | None = None

    @field_validator("fact", "evidence_text")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("blank_fact")
        return value.strip()

    @field_validator("topic_paths")
    @classmethod
    def topics(cls, values):
        for path in values:
            if "//" in path or len(normalize_topic_path(path)) > 3:
                raise ValueError("invalid_topic_path")
        return list(dict.fromkeys(values))

    @field_validator("valid_from", "valid_to", "expires_at")
    @classmethod
    def aware(cls, value):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("naive_validity")
        return value

    @model_validator(mode="after")
    def interval(self):
        if self.valid_from and self.valid_to and self.valid_to <= self.valid_from:
            raise ValueError("invalid_validity_interval")
        if self.valid_from and self.expires_at and self.expires_at <= self.valid_from:
            raise ValueError("invalid_expiration_interval")
        return self


class FactBatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    facts: Annotated[list[ExtractedMemoryFact], Field(max_length=20)]


_ASSERTION = re.compile(r"^(?:请记住[，,:：]?|记住[，,:：]?)?\s*(?:我(?!们)|I\b|My\b|I'm\b)", re.I)
_NONFACT = re.compile(
    r'[?？"“”「」]|如果|假设|猜测|网页|文章|助手|朋友|同事|\b(?:if|maybe|perhaps|guess|assistant|article|website|friend|colleague|hypothetical)\b',
    re.I,
)


def validate_source_facts(batch: FactBatch, *, user_text: str, turn_id: str) -> FactBatch:
    if batch.facts and (not _ASSERTION.search(user_text.strip()) or _NONFACT.search(user_text)):
        raise ExtractionFailure("ambiguous_source_context")
    for fact in batch.facts:
        if not fact.is_explicit_user_fact or fact.source_turn_id != turn_id:
            raise ExtractionFailure("unverified_source")
        if (
            fact.evidence_text not in user_text
            or not _ASSERTION.search(fact.evidence_text)
            or _NONFACT.search(fact.evidence_text)
        ):
            raise ExtractionFailure("unverified_user_assertion")
        start = user_text.find(fact.evidence_text)
        end = start + len(fact.evidence_text)
        boundaries = "。.!！？?；;，,\n"
        if (start and user_text[start - 1] not in boundaries) or (
            end < len(user_text) and fact.evidence_text[-1] not in boundaries and user_text[end] not in boundaries
        ):
            raise ExtractionFailure("incomplete_evidence_span")
        # Exact/canonical equivalence deliberately sacrifices general paraphrase
        # recall to prevent a model from changing polarity or inventing attributes.
        if canonical_fact(fact.fact) != canonical_fact(fact.evidence_text):
            raise ExtractionFailure("unsupported_fact_rewrite")
        literals = re.findall(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})",
            fact.evidence_text,
        )
        timestamps = []
        for literal in literals:
            try:
                timestamps.append(datetime.fromisoformat(literal.replace("Z", "+00:00")))
            except ValueError:
                pass
        for value in (fact.valid_from, fact.valid_to, fact.expires_at):
            if value is not None and (
                value not in timestamps
                or not re.search(r"有效|截止|过期|\b(?:valid|expires?|until)\b", fact.evidence_text, re.I)
            ):
                raise ExtractionFailure("ungrounded_validity")
    return batch


async def extract_event_facts(*, user, agent, user_text: str, turn_id: str) -> FactBatch:
    from langchain_core.messages.chat import ChatMessage

    from khoj.database.adapters import AgentAdapters, ConversationAdapters
    from khoj.database.models import ChatModel
    from khoj.processor.conversation.openai.utils import StructuredOutputSupport, get_structured_output_support
    from khoj.routers.helpers import send_message_to_model

    agent_model = await AgentAdapters.aget_agent_chat_model(agent, user) if agent else None
    model = await ConversationAdapters.aget_default_chat_model(user, agent_model)
    if model is None:
        raise ExtractionFailure("model_unconfigured")
    if model.model_type in (ChatModel.ModelType.OPENAI, ChatModel.ModelType.DEEPSEEK):
        api = model.ai_model_api
        support = get_structured_output_support(
            model.name, api.api_base_url if api else None, provider_type=model.model_type
        )
        if support == StructuredOutputSupport.NONE:
            raise ExtractionFailure("unsupported_structured_output")
    instruction = (
        "Return JSON only matching this schema. Extract at most 20 atomic durable user facts. "
        "Only explicit first-person assertions from the supplied persisted user turn are evidence. "
        "Do not infer facts from questions, quotations, assistant guesses or tools. Preserve negation. "
        "For safety copy each atomic source assertion verbatim as both fact and evidence_text. "
        "source_turn_id must equal the supplied turn_id. topic_paths have at most 3 levels. "
        "operation_hint is only a proposal: no user/agent IDs, memory IDs or delete commands. "
        'Return {"facts":[]} for smalltalk or no reliable durable fact. JSON schema: '
        + json.dumps(FactBatch.model_json_schema())
    )
    messages = [
        ChatMessage(role="system", content=instruction),
        ChatMessage(role="user", content=json.dumps({"turn_id": turn_id, "user_text": user_text}, ensure_ascii=False)),
    ]
    response = await asyncio.wait_for(
        asyncio.to_thread(
            send_message_to_model,
            chat_model=model,
            truncated_messages=messages,
            response_type="json_object",
            response_schema=FactBatch,
            tools=None,
            deepthought=False,
            tracer={},
        ),
        timeout=30,
    )
    text = getattr(response, "text", None)
    if not isinstance(text, str) or not text.strip() or len(text) > 40000:
        raise ExtractionFailure("invalid_response")
    try:
        batch = FactBatch.model_validate_json(text)
    except (ValueError, TypeError) as error:
        raise ExtractionFailure("invalid_json_schema") from error
    return validate_source_facts(batch, user_text=user_text, turn_id=turn_id)
