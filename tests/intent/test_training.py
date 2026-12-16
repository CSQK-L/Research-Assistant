import json
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml
from PIL import Image

from khoj.processor.intent.model import IntentMLP
from scripts.intent.evaluate_model import evaluate, selective
from scripts.intent.generate_embeddings import generate
from scripts.intent.prepare_training_data import DEFAULT_LABELS, prepare
from scripts.intent.train_logistic_regression import train_baseline
from scripts.intent.train_mlp import train


def test_mlp_logits_dropout_and_updates():
    torch.manual_seed(42)
    head = IntentMLP(384, 128, 11)
    assert sum(p.numel() for p in head.parameters()) == 50699
    x = torch.ones((5, 384))
    logits = head(x)
    assert logits.shape == (5, 11) and not torch.equal(logits, head(x))
    opt = torch.optim.AdamW(head.parameters())
    torch.nn.functional.cross_entropy(logits, torch.arange(5)).backward()
    before = head.classifier[0].weight.detach().clone()
    opt.step()
    assert not torch.equal(head.classifier[0].weight, before)
    head.eval()
    assert head(x[0]).shape == (11,)
    torch.testing.assert_close(head(x)[0], head(x[0]))


def test_other_rejected_and_missing_class(tmp_path):
    p = np.array([[0.1, 0.9], [0.6, 0.4], [0.8, 0.2]])
    names = ["online", "other"]
    y = np.array([0, 0, 0])
    stats = selective(p, y, names)
    assert stats["0.50"]["coverage"] == pytest.approx(2 / 3)
    assert stats["0.95"]["selective_accuracy"] is None
    rows = [dict(text="q", locale="en", id=str(i)) for i in range(3)]
    metrics = evaluate(tmp_path, p, y, rows, names)
    assert metrics["missing_classes"] == ["other"]
    assert metrics["by_locale"]["en"]["matrix"] == [[2, 1], [0, 0]]


@pytest.fixture
def trained(tmp_path, monkeypatch):
    from khoj.processor.intent.encoder import IntentEncoder
    from tests.intent.test_encoder import TinyEncoder

    monkeypatch.setattr("khoj.processor.intent.encoder.SentenceTransformer", TinyEncoder)
    data = tmp_path / "data"
    p = tmp_path / "data.jsonl"
    p.write_text(
        "".join(json.dumps(dict(text=f"q{i:03}", label_id=[2, 10][i % 2], id=str(i))) + "\n" for i in range(40))
    )
    prepare(p, DEFAULT_LABELS, data, allow_subset=True)
    folder = tmp_path / "features"
    generate(data, folder, IntentEncoder("tiny", "b" * 40))
    cfg = yaml.safe_load(Path("configs/intent/mlp_prototype.yaml").read_text())
    cfg["training"].update(learning_rate=1e-10, early_stopping_patience=2, max_epochs=6)
    out = tmp_path / "model"
    train(folder, out, cfg)
    return folder, out


def test_training_and_baseline(trained, tmp_path):
    folder, out = trained
    baseline = tmp_path / "baseline"
    train_baseline(folder, baseline)
    history = json.loads((out / "training_history.json").read_text())
    assert len(history) == 3
    meta = json.loads((out / "manifest.json").read_text())
    assert meta["best_epoch"] == 1
    assert meta["metrics"]["macro_f1"] == history[0]["validation_macro_f1"]
    for folder in (out, baseline):
        assert len((folder / "misclassified_samples.jsonl").read_text().splitlines()) == 4
        assert np.array(json.loads((folder / "confusion_matrix.json").read_text())["matrix"]).shape == (2, 2)
        Image.open(folder / "confusion_matrix_normalized.png").verify()
    for name in ("train_loss", "validation_loss", "accuracy_curve", "macro_f1_curve"):
        Image.open(out / f"{name}.png").verify()


def test_predict_batch_and_mismatch(trained, tmp_path):
    from khoj.processor.intent.classifier import IntentClassifier
    from scripts.intent.benchmark_intent import benchmark

    _, out = trained
    clf = IntentClassifier(out)
    pred = clf.predict("hello")
    assert pred.label_id in (2, 10)
    assert pred.label == max(pred.probabilities, key=pred.probabilities.get)
    assert sum(pred.probabilities.values()) == pytest.approx(1)
    assert clf.predict_batch(["hello", "你好"])[0].probabilities == pytest.approx(pred.probabilities)
    with pytest.raises(ValueError):
        clf.predict("  ")
    measured = benchmark(out, ["q1", "q2"], warmup=1, repeats=2)
    assert measured["warm"]["total_latency_ms"]["p99"] >= measured["warm"]["total_latency_ms"]["p50"] > 0
    for filename in ("labels", "embedding_config", "model_config"):
        path = out / f"{filename}.json"
        original = path.read_bytes()
        obj = json.loads(original)
        if isinstance(obj, list):
            obj.reverse()
        else:
            obj[next(iter(obj))] = "wrong"
        path.write_text(json.dumps(obj))
        with pytest.raises(ValueError, match=filename):
            IntentClassifier(out)
        path.write_bytes(original)
    with (out / "model.safetensors").open("ab") as stream:
        stream.write(b"broken")
    with pytest.raises(ValueError, match="checksum"):
        IntentClassifier(out)
