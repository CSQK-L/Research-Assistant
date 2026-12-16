"""Evaluate a saved experiment on its own internal validation features."""

import argparse
import logging
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np
import torch
from scipy.special import expit, softmax
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from khoj.processor.intent.model import load_head
from scripts.intent.generate_embeddings import load_features, read_json
from scripts.intent.massive_data import sha256_file
from scripts.intent.plots import matrix_plot
from scripts.intent.prepare_training_data import DEFAULT_LABELS, write_json, write_rows


def selective(probs: np.ndarray, y: np.ndarray, names: list[str]) -> dict:
    pred = probs.argmax(1)
    eligible = np.array(names)[pred] != "other"
    results = {}
    for threshold in (0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95):
        keep = eligible & (probs.max(1) >= threshold)
        acc = float((pred[keep] == y[keep]).mean()) if keep.any() else None
        results[f"{threshold:.2f}"] = dict(
            coverage=float(keep.mean()),
            rejection_rate=float((~keep).mean()),
            selective_accuracy=acc,
            selective_risk=None if acc is None else 1 - acc,
        )
    return results


def scores(y: np.ndarray, pred: np.ndarray, names: list[str]) -> dict:
    ids = list(range(len(names)))
    report = classification_report(y, pred, labels=ids, target_names=names, output_dict=True, zero_division=0)
    macro = report["macro avg"]
    matrix = confusion_matrix(y, pred, labels=ids)
    return dict(
        accuracy=accuracy_score(y, pred),
        macro_precision=macro["precision"],
        macro_recall=macro["recall"],
        macro_f1=macro["f1-score"],
        weighted_f1=report["weighted avg"]["f1-score"],
        per_class={k: report[k] for k in names},
        matrix=matrix.tolist(),
        missing_classes=[k for k in names if not report[k]["support"]],
    )


def evaluate(folder: Path, probs: np.ndarray, y: np.ndarray, rows: list[dict], names: list[str]) -> dict:
    if probs.shape != (len(rows), len(names)) or len(y) != len(rows) or not np.allclose(probs.sum(1), 1):
        raise ValueError("Invalid prediction shape or probabilities")
    pred = probs.argmax(1)
    metrics = scores(y, pred, names)
    locales = np.array([r["locale"] for r in rows])
    by_locale = {}
    for lang in sorted(set(locales)):
        mask = locales == lang
        by_locale[lang] = scores(y[mask], pred[mask], names)
    metrics.update(labels=names, by_locale=by_locale, thresholds=selective(probs, y, names))
    matrix = np.array(metrics["matrix"])
    norm = matrix / np.maximum(1, matrix.sum(axis=1, keepdims=True))
    matrix_plot(folder, matrix, names, False)
    matrix_plot(folder, norm, names, True)
    write_json(folder / "confusion_matrix.json", dict(labels=names, matrix=matrix.tolist(), normalized=norm.tolist()))
    errors = [
        dict(
            id=rows[i]["id"],
            text=rows[i]["text"],
            locale=rows[i]["locale"],
            true_label=names[y[i]],
            predicted_label=names[pred[i]],
            confidence=float(probs[i, pred[i]]),
        )
        for i in np.flatnonzero(pred != y)
    ]
    write_rows(folder / "misclassified_samples.jsonl", errors)
    write_json(folder / "metrics.json", metrics)
    logging.info("Internal validation accuracy %.5f, macro-F1 %.5f", metrics["accuracy"], metrics["macro_f1"])
    return metrics


def start_experiment(
    folder: Path,
    embedding_dir: Path,
    meta: dict,
    weights: Path,
    model: dict,
    training: dict,
    parameter_count: int,
    **extra,
) -> dict:
    digest = sha256_file(weights)
    for key, value in (
        ("model_config", model),
        ("training_config", training),
        ("labels", meta["labels"]),
        ("embedding_config", meta["encoder"]),
    ):
        write_json(folder / f"{key}.json", value)
    manifest = dict(
        model_version=f"{meta['dataset_version']}-{folder.name}-{digest[:12]}",
        model=model,
        seed=training["seed"],
        parameter_count=parameter_count,
        weights_sha256=digest,
        split_manifest=str(Path(meta["data_dir"]) / "split_manifest.json"),
        embedding_manifest_sha256=sha256_file(embedding_dir / "embedding_manifest.json"),
        dependencies={
            k: version(k)
            for k in (
                "torch",
                "numpy",
                "sentence-transformers",
                "transformers",
                "scikit-learn",
                "safetensors",
                "pillow",
            )
        },
        **{k: meta[k] for k in ("dataset_version", "split_sha256", "source", "encoder", "labels")},
        **extra,
    )
    write_json(folder / "manifest.json", manifest)
    return manifest


@torch.inference_mode()
def evaluate_saved(folder: Path, validation: tuple, output: Path) -> dict:
    x, y, rows = validation
    meta = read_json(folder / "manifest.json")
    names = [r["name"] for r in meta["labels"]]
    if meta["kind"] == "mlp":
        model, _ = load_head(folder)
        probs = model(torch.from_numpy(x)).softmax(1).numpy()
    else:
        path = folder / "logistic.npz"
        if sha256_file(path) != meta["weights_sha256"]:
            raise ValueError("Invalid logistic regression weights")
        with np.load(path, allow_pickle=False) as params:
            logits = x @ params["coef"].T + params["intercept"]
        if logits.shape[1] == 1:
            positive = expit(logits[:, 0])
            probs = np.column_stack((1 - positive, positive))
        else:
            probs = softmax(logits, axis=1)
    metrics = evaluate(output, probs, y, rows, names)
    if output == folder:
        meta["metrics"] = metrics
        write_json(folder / "manifest.json", meta)
    return metrics


def new_folder(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise FileExistsError(f"Experiment directory must be empty: {folder}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--embedding-dir", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    meta = read_json(args.model_dir / "manifest.json")
    if sha256_file(args.embedding_dir / "embedding_manifest.json") != meta["embedding_manifest_sha256"]:
        parser.error("Feature manifest mismatch")
    _, parts = load_features(args.embedding_dir, args.labels)
    new_folder(args.output_dir)
    evaluate_saved(args.model_dir, parts["validation"], args.output_dir)
