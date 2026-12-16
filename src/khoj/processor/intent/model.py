"""The standalone classification head and its safe weight format."""

import hashlib
import json
from pathlib import Path

import torch
from safetensors.torch import load_file
from torch import nn


class IntentMLP(nn.Module):
    def __init__(self, input_dim: int, hidden_dim: int, num_classes: int, dropout: float = 0.2):
        super().__init__()
        self.classifier = nn.Sequential(
            nn.Linear(input_dim, hidden_dim), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden_dim, num_classes)
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.classifier(x)


def load_head(folder: Path, device: str = "cpu") -> tuple[IntentMLP, dict]:
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for file, key in (("model_config", "model"), ("embedding_config", "encoder"), ("labels", "labels")):
        if json.loads((folder / f"{file}.json").read_text(encoding="utf-8")) != meta[key]:
            raise ValueError(f"Inconsistent {file}")
    labels = meta["labels"]
    if (
        len(labels) != meta["model"]["num_classes"]
        or [r["index"] for r in labels] != list(range(len(labels)))
        or [r["id"] for r in labels] != sorted({r["id"] for r in labels})
        or len({r["name"] for r in labels}) != len(labels)
    ):
        raise ValueError("Invalid labels or order")
    if meta["encoder"]["embedding_dimension"] != meta["model"]["input_dim"]:
        raise ValueError("Embedding dimension mismatch")
    path = folder / "model.safetensors"
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["weights_sha256"]:
        raise ValueError("Invalid weight checksum")
    model = IntentMLP(**meta["model"])
    model.load_state_dict(load_file(path), strict=True)
    return model.to(device).eval(), meta
