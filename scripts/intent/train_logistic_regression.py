"""Fit and score the linear baseline with the same frozen features and label order."""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.intent.evaluate_model import evaluate_saved, new_folder, start_experiment
from scripts.intent.generate_embeddings import load_features
from scripts.intent.prepare_training_data import DEFAULT_LABELS


def train_baseline(embedding_dir: Path, output_dir: Path, seed: int = 42, labels: Path = DEFAULT_LABELS) -> dict:
    meta, parts = load_features(embedding_dir, labels)
    new_folder(output_dir)
    x, y, _ = parts["train"]
    model = LogisticRegression(C=1.0, max_iter=1000, random_state=seed).fit(x, y)
    if not np.array_equal(model.classes_, np.arange(len(meta["labels"]))):
        raise ValueError("Unexpected class order")
    path = output_dir / "logistic.npz"
    np.savez(path, coef=model.coef_, intercept=model.intercept_)
    start_experiment(
        output_dir,
        embedding_dir,
        meta,
        path,
        dict(input_dim=x.shape[1], num_classes=len(model.classes_)),
        dict(seed=seed, C=model.C, max_iter=model.max_iter),
        model.coef_.size + model.intercept_.size,
        kind="logistic",
    )
    return evaluate_saved(output_dir, parts["validation"], output_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding-dir", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    logging.basicConfig(level=logging.INFO)
    train_baseline(**vars(parser.parse_args()))
