"""Candidate intents only. No routing, threshold or tool invocation."""

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

import torch

from .encoder import IntentEncoder
from .model import load_head


@dataclass(frozen=True)
class IntentPrediction:
    label: str
    label_id: int
    confidence: float
    probabilities: dict[str, float]
    embedding_latency_ms: float
    classifier_latency_ms: float
    total_latency_ms: float
    model_version: str


class IntentClassifier:
    def __init__(self, model_dir: Path | str, device: str = "cpu"):
        start = perf_counter()
        self.model, meta = load_head(Path(model_dir), device)
        self.head_load_ms = (perf_counter() - start) * 1000
        self.labels = meta["labels"]
        self.version = meta["model_version"]
        self.device = device
        cfg = meta["encoder"]
        self.encoder = IntentEncoder(
            device=device, **{k: cfg[k] for k in ("model_name", "model_revision", "max_length", "normalize", "prefix")}
        )
        if self.encoder.config != cfg:
            raise ValueError("Loaded embedding configuration differs from training")

    def predict(self, query: str) -> IntentPrediction:
        return self.predict_batch([query])[0]

    @torch.inference_mode()
    def predict_batch(self, queries: list[str]) -> list[IntentPrediction]:
        """Batch latency fields are amortized milliseconds per query."""
        start = perf_counter()
        vectors = self.encoder.encode(queries)
        encoded = perf_counter()
        scores = self.model(torch.from_numpy(vectors).to(self.device)).softmax(dim=-1).cpu().numpy()
        classified = perf_counter()
        predictions = []
        for row in scores:
            label = self.labels[row.argmax()]
            probabilities = {entry["name"]: float(row[entry["index"]]) for entry in self.labels}
            predictions.append((label, probabilities))
        scale = 1000 / len(queries)
        total = (perf_counter() - start) * scale
        return [
            IntentPrediction(
                label["name"],
                label["id"],
                probs[label["name"]],
                probs,
                (encoded - start) * scale,
                (classified - encoded) * scale,
                total,
                self.version,
            )
            for label, probs in predictions
        ]
