import asyncio
import csv
import json
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests.evals.memory import datasets, metrics
from tests.evals.memory.backends import LegacyMemoryBackend, TopicMemoryBackend
from tests.evals.memory.compare import compare_runs
from tests.evals.memory.ingest import assert_eval_database, ingest_history
from tests.evals.memory.run import evaluate, main


@pytest.fixture
def locomo(tmp_path):
    path = tmp_path / "locomo.json"
    path.write_text(
        json.dumps(
            [
                {
                    "sample_id": "s1",
                    "conversation": {
                        "speaker_a": "Ann",
                        "speaker_b": "Bob",
                        "session_1_date_time": "9:00 am on 1 May 2023",
                        "session_1": [
                            {"speaker": "Ann", "dia_id": "D1:1", "text": "I enjoy hiking."},
                            {"speaker": "Bob", "dia_id": "D1:2", "text": "Me too."},
                        ],
                    },
                    "qa": [
                        {"question": "What does Ann enjoy?", "answer": "hiking", "category": 4, "evidence": ["D1:1"]},
                        {
                            "question": "What do both enjoy?",
                            "answer": "hiking",
                            "category": 1,
                            "evidence": ["D1:1", "D1:2"],
                        },
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def persona(tmp_path):
    history = tmp_path / "data/chat_history_32k/history_persona7.json"
    history.parent.mkdir(parents=True)
    history.write_text(
        json.dumps(
            {
                "metadata": {"persona_id": 7},
                "chat_history": [
                    {"role": "user", "content": "I take the stairs.", "preference": "SECRET"},
                    {"role": "assistant", "content": "Understood."},
                ],
            }
        )
    )
    path = tmp_path / "benchmark.csv"
    row = {
        "persona_id": "7",
        "user_query": json.dumps({"role": "user", "content": "Which route?"}),
        "correct_answer": "Stairs",
        "incorrect_answers": json.dumps(["Lift", "Taxi", "Train"]),
        "chat_history_32k_link": "data/chat_history_32k/history_persona7.json",
        "pref_type": "implicit",
        "preference": "SECRET",
        "related_conversation_snippet": "GOLD",
    }
    with path.open("w") as f:
        writer = csv.DictWriter(f, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    return path


def test_locomo_loader(locomo):
    case = datasets.load_locomo(locomo)[0]
    assert (case.history[0].session, case.history[0].speaker, case.history[0].source_id) == ("session_1", "Ann", "D1:1")
    assert case.history[0].timestamp == "9:00 am on 1 May 2023"
    assert case.category == "single_hop"
    assert case.evidence_ids == ("D1:1",)


def test_personamem_loader(persona):
    case = datasets.load_personamem(persona, persona.parent)[0]
    assert (case.user_id, case.query, case.reference_answer) == ("7", "Which route?", "Stairs")
    assert len(case.options) == 4
    assert len(case.history) == 2


def test_deterministic_sampling(locomo):
    cases = datasets.load_locomo(locomo)
    assert datasets.sample_cases(cases, 2, 42) == datasets.sample_cases(list(reversed(cases)), 2, 42)
    with pytest.raises(ValueError):
        datasets.sample_cases(cases, 3, 42)


def test_no_gold_label_leakage(locomo, persona):
    for case in [*datasets.load_locomo(locomo), *datasets.load_personamem(persona, persona.parent)]:
        value = asdict(case.request())
        assert set(value) == {"case_id", "user_id", "query", "history"}
        assert not {"reference_answer", "evidence_ids", "metadata", "options"} & value.keys()
        assert "SECRET" not in json.dumps(value)
        assert "GOLD" not in json.dumps(value)


def test_evidence_recall():
    assert metrics.evidence_scores(["a", "a", "x"], ["a", "b"], 5, True) == (0.5, 0.0)
    assert metrics.evidence_scores([], [], 5, True) == (None, None)
    assert metrics.evidence_scores(["a"], ["a"], 5, False) == (None, None)


def test_accuracy_and_f1():
    assert metrics.normalized_token_f1("the red fox", "red fox") == 1
    assert metrics.normalized_token_f1("red", "red fox") == pytest.approx(2 / 3)
    assert metrics.normalized_token_f1("dog", "fox") == 0
    assert metrics.normalized_token_f1(None, "fox") is None
    assert metrics.choice_accuracy("B", ("red", "blue"), "blue") == (1, False)
    assert metrics.choice_accuracy("A", ("red", "blue"), "blue") == (0, False)
    assert metrics.choice_accuracy("maybe A or B", ("red", "blue"), "blue") == (0, True)
    assert metrics.choice_accuracy(None, ("red", "blue"), "blue") == (None, False)


def run_data():
    config = {"dataset": "locomo", "phase": "retrieval", "top_k": 10, "seed": 42}
    row = {
        "case_id": "a",
        "dataset": "locomo",
        "evidence_recall_at_5": 0.5,
        "evidence_recall_at_10": 1,
        "answer_score": None,
        "retrieval_ms": 4,
        "memory_tokens": 20,
    }
    return {"config": config, "cases": [row]}


def test_variant_comparison():
    a = run_data()
    b = json.loads(json.dumps(a))
    b["cases"][0]["evidence_recall_at_5"] = 1
    result = compare_runs(a, b)
    assert result["improved"] == ["a"]
    assert result["left"]["evidence_recall_at_5"]["mean"] == 0.5
    b["cases"][0]["case_id"] = "different"
    with pytest.raises(ValueError, match="case"):
        compare_runs(a, b)


@pytest.mark.parametrize("key,value", [("top_k", 5), ("phase", "end-to-end"), ("seed", 9)])
def test_comparison_rejects_parameters(key, value):
    a, b = run_data(), run_data()
    b["config"][key] = value
    with pytest.raises(ValueError):
        compare_runs(a, b)


def test_unavailable_topic_backend():
    for variant in ("topic", "topic_no_index"):
        with pytest.raises(NotImplementedError, match="MemoryService"):
            TopicMemoryBackend(variant)


def test_safe_eval_data_isolation():
    for name in ("khoj", "postgres", "test_khoj"):
        with pytest.raises(ValueError):
            assert_eval_database(name)
    assert_eval_database("test_memory_eval_local")


def test_legacy_order_mapping_and_budget(locomo):
    case = datasets.load_locomo(locomo)[0]
    one = SimpleNamespace(id=1, raw="first")
    two = SimpleNamespace(id=2, raw="second")
    adapters = SimpleNamespace(
        pull_memories=AsyncMock(return_value=[two]), search_memories=AsyncMock(return_value=[one, two])
    )
    backend = LegacyMemoryBackend("user", {1: "D1:1", 2: "D1:2"}, adapters=adapters)
    result = asyncio.run(backend.retrieve(case.request(), top_k=10))
    assert [h.source_id for h in result.hits] == ["D1:2", "D1:1"]
    assert result.actual_mode == "recent+vector"
    assert adapters.search_memories.call_args.kwargs["query"] == case.query


def test_no_external_model_calls_in_unit_tests(locomo, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    case = datasets.load_locomo(locomo)[0]
    backend = SimpleNamespace(
        retrieve=AsyncMock(return_value=SimpleNamespace(hits=[], actual_mode="mock", model_calls=0))
    )
    row = asyncio.run(evaluate(case, backend, top_k=10, max_memory_tokens=0))
    assert row["evidence_recall_at_5"] == 0
    assert row["answer_score"] is None
    assert row["memory_tokens"] == 0
    assert row["model_calls"] == 0


def test_dry_run_writes_manifest_without_scores(locomo, tmp_path):
    output = tmp_path / "dry.jsonl"
    assert (
        main(
            [
                "--dataset",
                "locomo",
                "--data-path",
                str(locomo),
                "--sample-size",
                "2",
                "--dry-run",
                "--output",
                str(output),
            ]
        )
        == 0
    )
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert len(rows) == 2
    assert rows[0]["status"] == "dry_run"
    assert rows[0]["evidence_recall_at_5"] is None
    manifest = json.loads(output.with_suffix(".manifest.json").read_text())
    assert len(manifest["case_ids"]) == 2
    assert manifest["config"]["dataset_sha256"]
    with pytest.raises(ValueError):
        compare_runs({"config": manifest["config"], "cases": rows}, {"config": manifest["config"], "cases": rows})


def test_bad_evidence_not_scored(locomo):
    data = json.loads(locomo.read_text())
    data[0]["qa"][0]["evidence"] = ["D999:1"]
    locomo.write_text(json.dumps(data))
    assert not datasets.load_locomo(locomo)[0].evidence_mappable


def test_persona_path_traversal_rejected(persona):
    content = persona.read_text().replace("data/chat_history_32k/history_persona7.json", "../outside.json")
    persona.write_text(content)
    with pytest.raises(ValueError, match="path"):
        datasets.load_personamem(persona, persona.parent)


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    import socket

    def refuse(*args, **kwargs):
        raise AssertionError("Offline unit test attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)


def test_token_budget_and_cutoff(locomo):
    from tests.evals.memory.backends import MemoryHit, RetrievalResult

    case = datasets.load_locomo(locomo)[0]
    backend = SimpleNamespace(
        retrieve=AsyncMock(
            return_value=RetrievalResult(
                [MemoryHit("1", "D1:1", "one two"), MemoryHit("2", "D1:2", "three four")], "mock", 0
            )
        )
    )
    row = asyncio.run(evaluate(case, backend, top_k=5, max_memory_tokens=2, token_counter=lambda s: len(s.split())))
    assert row["injected_memories"] == "one two"
    assert row["memory_tokens"] == 2
    assert row["candidate_count"] == 2
    assert row["evidence_recall_at_5"] == 1
    assert row["evidence_recall_at_10"] is None


def test_legacy_rejects_foreign_memory(locomo):
    case = datasets.load_locomo(locomo)[0]
    adapters = SimpleNamespace(
        pull_memories=AsyncMock(return_value=[SimpleNamespace(id=9, raw="private")]),
        search_memories=AsyncMock(return_value=[]),
    )
    backend = LegacyMemoryBackend("eval-user", {}, adapters=adapters)
    with pytest.raises(ValueError, match="outside"):
        asyncio.run(backend.retrieve(case.request(), top_k=10))


def test_ingest_identity_independent_of_gold_and_variant(locomo):
    from tests.evals.memory.ingest import corpus_identity

    case = datasets.load_locomo(locomo)[0]
    other = replace(case, reference_answer="SECRET", evidence_ids=("GOLD",), query="Different query")
    store = SimpleNamespace(prepare=AsyncMock(return_value=("eval-user", {1: "D1:1"})))
    assert asyncio.run(ingest_history(other.request(), store)) == ("eval-user", {1: "D1:1"})
    assert corpus_identity(case.request()) == corpus_identity(other.request())
    assert corpus_identity(case.request()) != corpus_identity(replace(case, user_id="another").request())
    assert store.prepare.call_args.args[1] == case.history


def test_django_ingest_idempotent_and_collision_safe(locomo, monkeypatch):
    """Exercise real store control flow; mock ORM and embedding boundary only."""
    import sys
    from contextlib import nullcontext
    from unittest.mock import MagicMock

    from tests.evals.memory.ingest import DjangoEvalStore, MARKER
    from django.utils import timezone

    monkeypatch.setattr(timezone, "now", lambda: "test-clock")

    user = SimpleNamespace(pk=1, first_name=MARKER, is_active=False, has_usable_password=lambda: False)
    memories = []
    manager = MagicMock()
    manager.filter.return_value.order_by.side_effect = lambda *args: list(memories)
    users = MagicMock()

    def get_or_create(username, defaults):
        user.email = defaults["email"]
        return user, not memories

    users.get_or_create.side_effect = get_or_create
    users.select_for_update.return_value.get.return_value = user

    async def save_memory(user, memory):
        row = SimpleNamespace(id=len(memories) + 1, raw=memory, agent_id=None, search_model_id=1)
        memories.append(row)
        return row

    monkeypatch.setitem(
        sys.modules,
        "django.db",
        SimpleNamespace(
            connection=SimpleNamespace(settings_dict={"NAME": "test_memory_eval_unit"}, vendor="postgresql"),
            transaction=SimpleNamespace(atomic=nullcontext),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "khoj.database.adapters",
        SimpleNamespace(
            UserMemoryAdapters=SimpleNamespace(save_memory=save_memory),
            get_default_search_model=lambda: SimpleNamespace(pk=1),
        ),
    )
    monkeypatch.setitem(
        sys.modules,
        "khoj.database.models",
        SimpleNamespace(KhojUser=SimpleNamespace(objects=users), UserMemory=SimpleNamespace(objects=manager)),
    )
    case = datasets.load_locomo(locomo)[0]
    store = DjangoEvalStore("test_memory_eval_unit", "unit-weights")
    first = store._prepare("test-identity", case.history)
    second = store._prepare("test-identity", case.history)
    assert first[1] == second[1] == {1: "D1:1", 2: "D1:2"}
    assert len(memories) == 2
    user.first_name = "real-user"
    with pytest.raises(ValueError, match="collision"):
        store._prepare("test-identity", case.history)
    user.first_name = MARKER
    memories.append(SimpleNamespace(id=99, raw="private memory", agent_id=None, search_model_id=1))
    with pytest.raises(ValueError, match="Foreign"):
        store._prepare("test-identity", case.history)


def test_score_cli_and_comparison(locomo, tmp_path):
    from tests.evals.memory.compare import load_run, main as compare_main
    from tests.evals.memory.run import write_results, file_sha256

    cases = datasets.sample_cases(datasets.load_locomo(locomo), 2, 42, 4)
    backend = SimpleNamespace(
        retrieve=AsyncMock(return_value=SimpleNamespace(hits=[], actual_mode="mock", model_calls=0))
    )
    rows = [asyncio.run(evaluate(c, backend, top_k=10, max_memory_tokens=2048)) for c in cases]
    config = {
        "dataset": "locomo",
        "dataset_sha256": file_sha256(locomo),
        "sample_sha256": datasets.digest([datasets.case_fingerprint(c) for c in cases]),
        "seed": 42,
        "top_k": 10,
        "max_memory_tokens": 2048,
        "variant": "legacy",
        "phase": "retrieval",
    }
    original = tmp_path / "retrieval.jsonl"
    write_results(original, config, cases, rows)
    predictions = tmp_path / "predictions.jsonl"
    predictions.write_text("".join(json.dumps({"case_id": c.case_id, "prediction": "hiking"}) + "\n" for c in cases))
    output = tmp_path / "scored.jsonl"
    args = [
        "--dataset",
        "locomo",
        "--data-path",
        str(locomo),
        "--sample-size",
        "2",
        "--phase",
        "score",
        "--retrieval-results",
        str(original),
        "--predictions-path",
        str(predictions),
        "--answer-model",
        "unit-fixture-v1",
        "--output",
        str(output),
    ]
    assert main(args) == 0
    scored = load_run(output)
    assert [r["answer_score"] for r in scored["cases"]] == [1, 1]
    assert all(r["phase"] == "score" for r in scored["cases"])
    inputs = output.with_suffix(".inputs.jsonl").read_text()
    assert "reference_answer" not in inputs and "evidence_ids" not in inputs
    report = tmp_path / "comparison.json"
    assert compare_main([str(output), str(output), "--output", str(report)]) == 0
    assert json.loads(report.read_text())["paired"]["answer_score"]["mean_delta"] == 0
    assert main(args) == 2  # Refuse overwriting prior result artifacts.


def test_persona_reused_history_cannot_cross_users(persona):
    with persona.open() as file:
        reader = csv.DictReader(file)
        row = next(reader)
        fields = reader.fieldnames
    other = {**row, "persona_id": "8"}
    with persona.open("w") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        writer.writerows([row, other])
    with pytest.raises(ValueError, match="persona_id"):
        datasets.load_personamem(persona, persona.parent)


def test_loader_rejects_malformed_root(locomo):
    locomo.write_text("[null]")
    with pytest.raises(ValueError):
        datasets.load_locomo(locomo)


def test_embedding_changes_cannot_reuse_old_vectors(locomo):
    from tests.evals.memory.ingest import corpus_identity

    request = datasets.load_locomo(locomo)[0].request()
    assert corpus_identity(request, "weights-v1") != corpus_identity(request, "weights-v2")
    assert corpus_identity(request, "weights-v1") == corpus_identity(request, "weights-v1")


def test_embedded_database_startup_is_not_allowed(tmp_path, monkeypatch):
    from tests.evals.memory.ingest import initialize_django

    monkeypatch.setenv("USE_EMBEDDED_DB", "true")
    with pytest.raises(ValueError, match="USE_EMBEDDED_DB"):
        initialize_django("test_memory_eval_unit", str(tmp_path))
