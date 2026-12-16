"""Extract or verify a versioned pair of frozen train/validation arrays."""

import argparse
import json
import logging
import platform
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import torch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from khoj.processor.intent.encoder import DEFAULT_MODEL, IntentEncoder, validate_embeddings
from scripts.intent.mapping_loader import load_label_config
from scripts.intent.massive_data import sha256_file
from scripts.intent.prepare_training_data import DEFAULT_LABELS, SPLITS, read_rows, write_json


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def dataset(data_dir: Path, labels: Path) -> tuple[dict, dict]:
    path = data_dir / "split_manifest.json"
    split = read_json(path)
    if sha256_file(Path(split["source"]["path"])) != split["source"]["sha256"]:
        raise ValueError("Training source changed. Audit and split the new data before encoding.")
    catalog = load_label_config(labels)
    mapping = split["labels"]
    order = {r["id"]: r["name"] for r in catalog["labels"]}
    active = {m["id"] for m in mapping}
    expected = [(i, order[i]) for i in sorted(order) if i in active]
    if sha256_file(labels) != split["source"]["labels_sha256"] or mapping != [
        dict(index=i, id=k, name=v) for i, (k, v) in enumerate(expected)
    ]:
        raise ValueError("Label configuration mismatch")
    index = {r["id"]: r["index"] for r in mapping}
    parts = {}
    for name in SPLITS:
        source = data_dir / f"{name}.jsonl"
        rows = read_rows(source)
        if (
            sha256_file(source) != split[name]["sha256"]
            or [r["id"] for r in rows] != split[name]["ids"]
            or [r["split_group"] for r in rows] != split[name]["groups"]
            or any(order[r["label_id"]] != r["label"] for r in rows)
        ):
            raise ValueError(f"Invalid {name} data or order")
        y = np.array([index[r["label_id"]] for r in rows], dtype=np.int64)
        parts[name] = (y, rows)
    return dict(
        data_dir=str(data_dir),
        split_sha256=sha256_file(path),
        dataset_version=split["dataset_version"],
        source=split["source"],
        labels=mapping,
    ), parts


def load_features(folder: Path, labels: Path = DEFAULT_LABELS) -> tuple[dict, dict]:
    meta = read_json(folder / "embedding_manifest.json")
    data, parts = dataset(Path(meta["data_dir"]), labels)
    if any(meta[k] != v for k, v in data.items()):
        raise ValueError("Stale data or label version")
    if meta["encoder"]["dtype"] != "float32" or meta["frozen_parameters"] != meta["total_parameters"]:
        raise ValueError("Expected frozen float32 embeddings")
    result = {}
    for name, (expected, rows) in parts.items():
        xfile, yfile, ids = [
            folder / f"{name}_{suffix}" for suffix in ("embeddings.npy", "labels.npy", "sample_ids.json")
        ]
        for path in (xfile, yfile, ids):
            if sha256_file(path) != meta["files"][path.name]["sha256"]:
                raise ValueError(f"Corrupt cache: {path}")
        x = np.load(xfile, allow_pickle=False)
        y = np.load(yfile, allow_pickle=False)
        validate_embeddings(x, len(rows), meta["encoder"])
        if y.dtype != np.int64 or not np.array_equal(y, expected) or read_json(ids) != [r["id"] for r in rows]:
            raise ValueError("Feature/label/sample order mismatch")
        result[name] = (x, y, rows)
    return meta, result


def generate(
    data_dir: Path, output_dir: Path, encoder: IntentEncoder, batch_size: int = 32, labels: Path = DEFAULT_LABELS
) -> dict:
    data, parts = dataset(data_dir, labels)
    key = {**data, "encoder": encoder.config}
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = output_dir / "embedding_manifest.json"
    if manifest.exists() and encoder.config["resolved_commit"]:
        try:
            saved = read_json(manifest)
            if all(saved[k] == v for k, v in key.items()):
                load_features(output_dir, labels)
                return {**saved, "cache_hit": True}
        except (OSError, KeyError, TypeError, ValueError) as exc:
            logging.warning("Invalid feature cache: %s", exc)
    files = {}
    elapsed = 0
    count = 0
    for name, (y, rows) in parts.items():
        logging.info("Encoding %d %s samples", len(rows), name)
        texts = [r["text"] for r in rows]
        start = perf_counter()
        x = encoder.encode(texts, batch_size=batch_size)
        elapsed += perf_counter() - start
        count += len(rows)
        np.save(output_dir / f"{name}_embeddings.npy", x, allow_pickle=False)
        np.save(output_dir / f"{name}_labels.npy", y, allow_pickle=False)
        write_json(output_dir / f"{name}_sample_ids.json", [r["id"] for r in rows])
        for suffix in ("embeddings.npy", "labels.npy", "sample_ids.json"):
            path = output_dir / f"{name}_{suffix}"
            files[path.name] = dict(sha256=sha256_file(path), bytes=path.stat().st_size)
    meta = dict(
        **key,
        files=files,
        load_seconds=encoder.load_seconds,
        encode_seconds=elapsed,
        ms_per_row=1000 * elapsed / count,
        rows_per_second=count / elapsed,
        batch_size=batch_size,
        device=str(encoder.model.device) if hasattr(encoder.model, "device") else encoder.device,
        cpu=platform.processor() or platform.machine(),
        threads=torch.get_num_threads(),
        frozen_parameters=sum(p.numel() for p in encoder.model.parameters() if not p.requires_grad),
        total_parameters=sum(p.numel() for p in encoder.model.parameters()),
    )
    write_json(manifest, meta)
    load_features(output_dir, labels)
    return {**meta, "cache_hit": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model-name", default=DEFAULT_MODEL)
    parser.add_argument("--model-revision")
    parser.add_argument("--max-length", type=int, default=256)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--prefix", default="query: ")
    parser.add_argument("--normalize", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    encoder = IntentEncoder(
        args.model_name, args.model_revision, args.device, args.max_length, args.normalize, args.prefix
    )
    logging.info("%s", generate(args.data_dir, args.output_dir, encoder, args.batch_size, args.labels))
