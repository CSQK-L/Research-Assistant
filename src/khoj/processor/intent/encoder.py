"""Shared frozen sentence encoder for offline extraction and prediction."""

import re
from time import perf_counter

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

DEFAULT_MODEL = "intfloat/multilingual-e5-small"


class IntentEncoder:
    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        model_revision: str | None = None,
        device: str = "cpu",
        max_length: int = 256,
        normalize: bool = True,
        prefix: str = "query: ",
    ):
        if max_length <= 0:
            raise ValueError("max_length must be positive")
        start = perf_counter()
        self.model = SentenceTransformer(model_name, device=device, revision=model_revision)
        self.model.requires_grad_(False)
        self.model.eval()
        self.model.max_seq_length = max_length
        self.model.default_prompt_name = None
        self.device = device
        self.load_seconds = perf_counter() - start
        self.embedding_dimension = self.model.get_sentence_embedding_dimension()
        self.prefix = prefix
        self.normalize = normalize
        commit = next(
            (
                m.config._commit_hash
                for m in self.model.modules()
                if getattr(getattr(m, "config", None), "_commit_hash", None)
            ),
            None,
        )
        if re.fullmatch("[a-f0-9]{40}", model_revision or ""):
            if commit and commit != model_revision:
                raise ValueError("Embedding revision mismatch")
            commit = model_revision
        self.config = dict(
            model_name=model_name,
            model_revision=commit or model_revision,
            resolved_commit=commit,
            embedding_dimension=self.embedding_dimension,
            max_length=max_length,
            normalize=normalize,
            prefix=prefix,
            dtype="float32",
        )

    @torch.inference_mode()
    def encode(self, texts: list[str], batch_size: int = 32) -> np.ndarray:
        if not texts or isinstance(texts, str) or any(not isinstance(t, str) or not t.strip() for t in texts):
            raise ValueError("Expected non-empty query strings")
        prepared = [t if t.startswith(self.prefix) else self.prefix + t for t in texts]
        x = self.model.encode(
            prepared,
            batch_size=batch_size,
            normalize_embeddings=self.normalize,
            convert_to_numpy=True,
            show_progress_bar=False,
            prompt=None,
        )
        x = np.asarray(x, dtype=np.float32)
        validate_embeddings(x, len(texts), self.config)
        return x

    def encode_one(self, text: str) -> np.ndarray:
        return self.encode([text])[0]


def validate_embeddings(x: np.ndarray, count: int, config: dict) -> None:
    if x.dtype != np.float32 or x.shape != (count, config["embedding_dimension"]) or not np.isfinite(x).all():
        raise ValueError("Invalid embedding shape, dtype or values")
    norms = np.linalg.norm(x, axis=1)
    if np.any(norms < 1e-8) or (config["normalize"] and not np.allclose(norms, 1, atol=1e-4)):
        raise ValueError("Invalid embedding norms")
