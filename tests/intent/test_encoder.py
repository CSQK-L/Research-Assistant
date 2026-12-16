import json

import numpy as np
import pytest
import torch

from khoj.processor.intent.encoder import IntentEncoder
from scripts.intent.generate_embeddings import generate, load_features
from scripts.intent.prepare_training_data import DEFAULT_LABELS, prepare


class TinyEncoder(torch.nn.Module):
    def __init__(self, model_name, device, revision):
        super().__init__()
        self.weight = torch.nn.Parameter(torch.ones(1))
        self.calls = []

    def get_sentence_embedding_dimension(self):
        return 2

    def encode(self, texts, *, batch_size, normalize_embeddings, convert_to_numpy, show_progress_bar, prompt):
        assert torch.is_inference_mode_enabled()
        self.calls.append(texts)
        x = np.array([[len(t), 1.0] for t in texts])
        return x / np.linalg.norm(x, axis=1, keepdims=True) if normalize_embeddings else x


@pytest.fixture
def encoder(monkeypatch):
    monkeypatch.setattr("khoj.processor.intent.encoder.SentenceTransformer", TinyEncoder)
    return IntentEncoder("tiny", model_revision="a" * 40)


def test_frozen_prefix_normalization(encoder):
    assert not encoder.model.training and not any(p.requires_grad for p in encoder.model.parameters())
    x = encoder.encode(["天气?", "query: hello!"])
    assert x.shape == (2, 2) and x.dtype == np.float32
    assert encoder.model.calls == [["query: 天气?", "query: hello!"]]
    np.testing.assert_allclose(np.linalg.norm(x, axis=1), 1, atol=1e-6)
    np.testing.assert_allclose(x[0], encoder.encode_one("天气?"))
    np.testing.assert_array_equal(IntentEncoder("tiny", prefix="", normalize=False).encode_one("a"), [1, 1])
    for t in ["", " ", None]:
        with pytest.raises(ValueError):
            encoder.encode_one(t)


def test_cache_checks_data_config_order_and_integrity(encoder, tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_text(
        "".join(json.dumps(dict(id=str(i), text=f"text {i}", label_id=[2, 10][i % 2])) + "\n" for i in range(40))
    )
    data = tmp_path / "data"
    out = tmp_path / "cache"
    prepare(path, DEFAULT_LABELS, data, allow_subset=True)
    assert generate(data, out, encoder)["cache_hit"] is False
    assert generate(data, out, encoder)["cache_hit"]
    assert len(encoder.model.calls) == 2
    meta, parts = load_features(out)
    x, y, rows = parts["train"]
    assert y.tolist() == [int(r["id"]) % 2 for r in rows]
    assert x.dtype == np.float32 and y.dtype == np.int64
    changed = IntentEncoder("tiny", prefix="", model_revision="a" * 40)
    assert not generate(data, out, changed)["cache_hit"]
    ids = out / "train_sample_ids.json"
    ids.write_text("[]")
    with pytest.raises(ValueError):
        load_features(out)
    assert not generate(data, out, changed)["cache_hit"]
    with (data / "validation.jsonl").open("a") as stream:
        stream.write("\n")
    with pytest.raises(ValueError):
        generate(data, out, changed)


@pytest.mark.parametrize("values", [[np.nan, 1], [np.inf, 0], [0, 0], [1, 1], [1, 0, 0]])
def test_validation_rejects_invalid_vectors(encoder, values):
    from khoj.processor.intent.encoder import validate_embeddings

    with pytest.raises(ValueError):
        validate_embeddings(np.array([values], dtype=np.float32), 1, encoder.config)


def test_changed_input_cannot_reuse_old_approval(encoder, tmp_path):
    p = tmp_path / "train.jsonl"
    p.write_text("".join(json.dumps({"text": f"question {i}", "label_id": i % 2}) + "\n" for i in range(30)))
    folder = tmp_path / "split"
    prepare(p, DEFAULT_LABELS, folder, allow_subset=True)
    cache = tmp_path / "features"
    generate(folder, cache, encoder)
    p.write_text("changed")
    with pytest.raises(ValueError, match="source"):
        generate(folder, cache, encoder)
    with pytest.raises(ValueError, match="source"):
        load_features(cache)
