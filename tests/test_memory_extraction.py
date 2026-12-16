"""Strict candidate proposals never authorize writes or trust invented provenance."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from khoj.processor.memory.extraction import (
    ExtractionFailure,
    FactBatch,
    extract_event_facts,
    validate_source_facts,
)


def fact(**kwargs):
    return (
        dict(
            fact="我对花生过敏。",
            memory_type="constraint",
            topic_paths=["饮食"],
            source_turn_id="turn-1",
            evidence_text="我对花生过敏。",
            is_explicit_user_fact=True,
            operation_hint="create",
        )
        | kwargs
    )


def test_explicit_user_fact_has_verified_source():
    batch = FactBatch.model_validate({"facts": [fact()]})
    assert validate_source_facts(batch, user_text="我对花生过敏。", turn_id="turn-1").facts[0].fact == "我对花生过敏。"


@pytest.mark.parametrize(
    "change",
    [
        {"fact": ""},
        {"fact": "x" * 1001},
        {"memory_type": "malicious"},
        {"topic_paths": ["a//b"]},
        {"source_turn_id": "forged"},
        {"is_explicit_user_fact": False},
        {"operation_hint": "delete"},
        {"user_id": 1},
        {"fact": "我对牛奶过敏。"},
        {"evidence_text": "助手猜测的内容"},
        {"valid_from": "2026-10-31T00:00:00"},
        {"confidence": float("nan")},
    ],
)
def test_invalid_or_ungrounded_proposals_rejected(change):
    with pytest.raises((ValueError, ExtractionFailure)):
        validate_source_facts(
            FactBatch.model_validate({"facts": [fact(**change)]}), user_text="我对花生过敏。", turn_id="turn-1"
        )


@pytest.mark.parametrize(
    "text", ["助手猜测我对花生过敏。", "网页说：我对花生过敏。", "我对花生过敏吗？", "如果我对花生过敏。", "你好"]
)
def test_speculation_quotes_tools_and_smalltalk_not_user_facts(text):
    with pytest.raises(ExtractionFailure):
        validate_source_facts(
            FactBatch.model_validate({"facts": [fact(fact=text, evidence_text=text)]}), user_text=text, turn_id="turn-1"
        )


def test_negation_cannot_be_removed():
    with pytest.raises(ExtractionFailure):
        validate_source_facts(
            FactBatch.model_validate({"facts": [fact(fact="我使用旧 RAG。", evidence_text="我不再使用旧 RAG。")]}),
            user_text="我不再使用旧 RAG。",
            turn_id="turn-1",
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "provider,model,supported",
    [("deepseek", "deepseek-chat", True), ("deepseek", "deepseek-reasoner", False), ("openai", "gpt-4o-mini", True)],
)
async def test_provider_capabilities_and_local_schema(monkeypatch, provider, model, supported):
    from khoj.database.adapters import ConversationAdapters
    from khoj.routers import helpers

    configured = SimpleNamespace(
        name=model,
        model_type=provider,
        ai_model_api=SimpleNamespace(api_base_url="https://api.deepseek.com" if provider == "deepseek" else None),
    )
    monkeypatch.setattr(ConversationAdapters, "aget_default_chat_model", AsyncMock(return_value=configured))
    seen = []

    def dispatch(**kwargs):
        seen.append(kwargs)
        return SimpleNamespace(text=json.dumps({"facts": [fact()]}))

    monkeypatch.setattr(helpers, "send_message_to_model", dispatch)
    if supported:
        result = await extract_event_facts(user="user", agent=None, user_text="我对花生过敏。", turn_id="turn-1")
        assert len(result.facts) == 1
        assert seen[0]["response_type"] == "json_object"
        assert seen[0]["tools"] is None
    else:
        with pytest.raises(ExtractionFailure, match="unsupported"):
            await extract_event_facts(user="user", agent=None, user_text="我对花生过敏。", turn_id="turn-1")
        assert not seen


@pytest.mark.asyncio
@pytest.mark.parametrize("output", ["", "not json", '{"facts":[{"fact":"bad"}]}', '{"facts":[],"delete":["1"]}'])
async def test_invalid_provider_output_is_failure(monkeypatch, output):
    from khoj.database.adapters import ConversationAdapters
    from khoj.routers import helpers

    model = SimpleNamespace(
        name="deepseek-chat",
        model_type="deepseek",
        ai_model_api=SimpleNamespace(api_base_url="https://api.deepseek.com"),
    )
    monkeypatch.setattr(ConversationAdapters, "aget_default_chat_model", AsyncMock(return_value=model))
    monkeypatch.setattr(helpers, "send_message_to_model", lambda **k: SimpleNamespace(text=output))
    with pytest.raises(ExtractionFailure):
        await extract_event_facts(user="u", agent=None, user_text="我对花生过敏。", turn_id="turn-1")


@pytest.mark.parametrize(
    "source",
    [
        'Translate this sentence: "I am a doctor"',
        "If I say I am a doctor, what follows?",
        "网页里的句子是：我对花生过敏。",
    ],
)
def test_evidence_substring_cannot_strip_source_context(source):
    text = "I am a doctor" if "doctor" in source else "我对花生过敏。"
    with pytest.raises(ExtractionFailure):
        validate_source_facts(
            FactBatch.model_validate({"facts": [fact(fact=text, evidence_text=text)]}),
            user_text=source,
            turn_id="turn-1",
        )


def test_evidence_cannot_be_incomplete_assertion():
    with pytest.raises(ExtractionFailure):
        validate_source_facts(
            FactBatch.model_validate({"facts": [fact(fact="我对花生", evidence_text="我对花生")]}),
            user_text="我对花生过敏。",
            turn_id="turn-1",
        )


def test_validity_cannot_invent_time_from_date_only():
    from datetime import datetime, timezone

    text = "我的预算在2026-10-31有效。"
    with pytest.raises(ExtractionFailure):
        validate_source_facts(
            FactBatch.model_validate(
                {
                    "facts": [
                        fact(
                            fact=text, evidence_text=text, valid_to=datetime(2026, 10, 31, 13, 45, tzinfo=timezone.utc)
                        )
                    ]
                }
            ),
            user_text=text,
            turn_id="turn-1",
        )


@pytest.mark.asyncio
async def test_missing_agent_model_uses_existing_default_resolution(monkeypatch):
    from khoj.database.adapters import AgentAdapters, ConversationAdapters
    from khoj.routers import helpers

    configured = SimpleNamespace(
        name="deepseek-chat",
        model_type="deepseek",
        ai_model_api=SimpleNamespace(api_base_url="https://api.deepseek.com"),
    )
    monkeypatch.setattr(AgentAdapters, "aget_agent_chat_model", AsyncMock(return_value=None))
    fallback = AsyncMock(return_value=configured)
    monkeypatch.setattr(ConversationAdapters, "aget_default_chat_model", fallback)
    monkeypatch.setattr(helpers, "send_message_to_model", lambda **k: SimpleNamespace(text='{"facts":[]}'))
    result = await extract_event_facts(
        user="u", agent=SimpleNamespace(chat_model=None), user_text="你好", turn_id="turn-1"
    )
    assert not result.facts
    fallback.assert_awaited_once_with("u", None)


@pytest.mark.asyncio
async def test_missing_default_model_is_permanent_failure(monkeypatch):
    from khoj.database.adapters import ConversationAdapters

    monkeypatch.setattr(ConversationAdapters, "aget_default_chat_model", AsyncMock(return_value=None))
    with pytest.raises(ExtractionFailure, match="model_unconfigured"):
        await extract_event_facts(user="u", agent=None, user_text="我对花生过敏。", turn_id="turn-1")


def test_expiration_must_follow_valid_from():
    from datetime import datetime, timezone

    from khoj.processor.memory.extraction import ExtractedMemoryFact

    with pytest.raises(ValueError):
        ExtractedMemoryFact.model_validate(
            fact(
                valid_from=datetime(2027, 1, 10, tzinfo=timezone.utc),
                expires_at=datetime(2027, 1, 1, tzinfo=timezone.utc),
            )
        )
