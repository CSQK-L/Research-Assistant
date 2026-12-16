"""Audit final labels and build an isolated, reproducible internal validation split."""

import argparse
import csv
import io
import json
import logging
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupShuffleSplit

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.intent.mapping_loader import load_label_config, unique_json_object
from scripts.intent.massive_data import sha256_file
from scripts.intent.schemas import REVIEW_COLUMNS

DEFAULT_LABELS = Path("data/intent/mappings/labels.json")
SPLITS = ("train", "validation")


def write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_rows(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def read_rows(path: Path) -> list[dict]:
    if path.suffix == ".csv":
        try:
            data = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            data = path.read_text(encoding="gb18030")
        reader = csv.DictReader(io.StringIO(data, newline=""))
        if len(set(reader.fieldnames or [])) != len(reader.fieldnames or []):
            raise ValueError("Duplicate CSV header")
        rows = list(reader)
        if tuple(reader.fieldnames or []) == REVIEW_COLUMNS:
            for row in rows:
                row["text"] = (row["text"] or "").removeprefix("'")
        return rows
    with path.open(encoding="utf-8-sig") as stream:
        return [json.loads(line, object_pairs_hook=unique_json_object) for line in stream if line.strip()]


def distribution(rows: list[dict]) -> dict:
    by_label = defaultdict(Counter)
    for row in rows:
        by_label[row["label"]][row["locale"]] += 1
    return {
        "count": len(rows),
        "by_label_locale": dict(by_label),
        **{f"by_{key}": Counter(row[key] for row in rows) for key in ("label", "locale", "source")},
    }


def reviewed(row: dict) -> bool:
    return str(row.get("reviewed", "")).strip().lower() == "true"


def validate(row: dict, names: dict, ids: dict, approved: bool) -> str | None:
    if not row["id"].strip():
        return "missing_id"
    if any(row.get(k, "train") != "train" for k in ("original_split", "split", "partition")):
        return "non_train"
    if not isinstance(row.get("text"), str) or not row["text"].strip():
        return "empty_text"
    if "\ufffd" in row["text"] or "\x00" in row["text"]:
        return "damaged_text"
    if str(row.get("annotation_reason", "")).strip().lower().startswith("exclude:") or row.get("status") in (
        "discarded",
        "excluded_by_sampling",
    ):
        return "explicit_exclusion"
    candidate = any(
        k in row for k in ("reviewed", "review_required", "suggested_label", "candidate_labels", "strategy")
    ) or row.get("status") in ("needs_review", "auto_labeled", "sampled_other")
    if candidate and not (reviewed(row) or approved):
        return "unreviewed"
    final = "final_label" in row or "final_label_id" in row or approved
    label = row.get("final_label" if final else "label")
    index = row.get("final_label_id" if final else "label_id")
    if not label and (approved or index in ("", None)):
        return "missing_label"
    if index not in ("", None):
        if not str(index).isdecimal() or int(index) not in ids:
            return "invalid_label"
        if label and label != ids[int(index)]:
            return "label_mismatch"
        label = ids[int(index)]
    if not isinstance(label, str) or label not in names:
        return "invalid_label"
    if final and row.get("label_id") not in ("", None, str(names[label]), names[label]):
        return "label_mismatch"
    row.update(label=label, label_id=names[label])
    return None


def audit(path: Path, labels: Path, approved_sha256: str | None = None) -> tuple[list[dict], dict]:
    digest = sha256_file(path)
    if approved_sha256 is not None and (path.suffix != ".csv" or digest != approved_sha256):
        raise ValueError("Explicit final_label approval requires a matching CSV SHA-256")
    config = load_label_config(labels)
    names = {r["name"]: r["id"] for r in config["labels"]}
    ids = {i: k for k, i in names.items()}
    rows = read_rows(path)
    if sha256_file(path) != digest:
        raise ValueError("Input changed while reading")
    for i, r in enumerate(rows):
        sample_id = r.get("id", f"row:{i}")
        r["id"] = "" if sample_id is None else str(sample_id)
        r["locale"] = r.get("locale") or "unknown"
        r["source"] = r.get("source") or ("massive" if r["id"].startswith("massive:") else "unknown")
    counts = Counter(r["id"] for r in rows)
    rejected = defaultdict(list)
    texts = defaultdict(set)
    candidates = []
    for r in rows:
        reason = "duplicate_id" if counts[r["id"]] > 1 else validate(r, names, ids, approved_sha256 is not None)
        if reason:
            rejected[reason].append(r["id"])
        else:
            candidates.append(r)
            texts[r["text"]].add(r["label"])
    conflicts = {t for t, values in texts.items() if len(values) > 1}
    valid = []
    for r in candidates:
        if r["text"] in conflicts:
            rejected["conflicting_text"].append(r["id"])
        else:
            valid.append(r)
    stats = distribution(valid)
    sizes = stats["by_label"]
    ratio = max(sizes.values()) / min(sizes.values()) if sizes else None
    groups = defaultdict(set)
    for r in rows:
        if r.get("group_id"):
            groups[r["group_id"]].add(r["locale"])
    report = dict(
        path=str(path),
        sha256=digest,
        approved_csv_sha256=approved_sha256,
        label_version=config["label_version"],
        labels_sha256=sha256_file(labels),
        total=len(rows),
        raw_unreviewed=sum("reviewed" in r and not reviewed(r) for r in rows),
        raw_final_labels=Counter(r.get("final_label") or "(blank)" for r in rows),
        raw_locales=Counter(r["locale"] for r in rows),
        raw_groups=len(groups),
        multilingual_groups=sum(len(g) > 1 for g in groups.values()),
        suspect_ids=[
            r["id"]
            for r in candidates
            if len(r["text"]) > 1024 or "??" in r["text"] or not any(c.isalnum() for c in r["text"])
        ],
        conflict_texts=len(conflicts),
        duplicate_text_rows=len(candidates) - len(texts),
        valid=stats,
        excluded=len(rows) - len(valid),
        reasons={k: len(v) for k, v in rejected.items()},
        excluded_ids=dict(rejected),
        missing_classes=[k for k in names if not sizes[k]],
        low_resource=[k for k, n in sizes.items() if n < 20],
        max_min_ratio=ratio,
        severe_imbalance=bool(ratio and ratio >= 10),
    )
    return valid, report


def connect_groups(rows: list[dict]) -> int:
    """Union transitive links, including translations of duplicate utterances."""
    parent = {}

    def root(key):
        parent.setdefault(key, key)
        while key != parent[key]:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    fallback = 0
    for r in rows:
        sample = ("id", r["id"])
        text = unicodedata.normalize("NFKC", r["text"]).casefold()
        keys = [("text", re.sub(r"[\W_]+", "", text) or text)]
        for field in ("group_id", "template_id", "parent_id"):
            if r.get(field) not in (None, ""):
                keys.append(("id" if field == "parent_id" else field, str(r[field])))
        if r["id"].startswith("massive:"):
            keys.append(("massive", r["id"].split(":")[-1]))
        elif r["source"] == "massive" and r.get("original_id") is not None:
            keys.append(("massive", str(r["original_id"])))
        if len(keys) == 1:
            fallback += 1
        for key in keys:
            parent[root(key)] = root(sample)
    for r in rows:
        r["split_group"] = root(("id", r["id"]))[1]
    return fallback


def split_rows(rows: list[dict], ratio: float, seed: int) -> dict:
    groups = [r["split_group"] for r in rows]
    labels = np.unique([r["label"] for r in rows], return_inverse=True)[1]
    strata = np.unique([(r["label"], r["locale"]) for r in rows], axis=0, return_inverse=True)[1]
    total = np.bincount(strata)
    best = None
    minimum = float("inf")
    sampler = GroupShuffleSplit(n_splits=128, test_size=ratio, random_state=seed)
    for train, val in sampler.split(rows, groups=groups):
        if any(len(set(labels[s])) != labels.max() + 1 for s in (train, val)):
            continue
        score = np.mean(np.abs(np.bincount(strata[val], minlength=len(total)) / total - ratio)) + abs(
            len(val) / len(rows) - ratio
        )
        if score < minimum:
            minimum = score
            best = {"train": [rows[i] for i in train], "validation": [rows[i] for i in val]}
    if best is None:
        raise ValueError("Cannot represent all selected classes in both splits")
    return best


def prepare(
    path: Path,
    labels: Path,
    output_dir: Path,
    validation_ratio: float = 0.2,
    seed: int = 42,
    allow_subset: bool = False,
    approved_sha256: str | None = None,
    dataset_version: str = "prototype_v1",
) -> dict:
    rows, report = audit(path, labels, approved_sha256)
    output_dir.mkdir(parents=True, exist_ok=True)
    if any(output_dir.iterdir()):
        raise FileExistsError("Choose an empty split directory")
    report["without_group_metadata"] = connect_groups(rows)
    if report["without_group_metadata"]:
        report["leakage_warning"] = (
            "For rows without provenance, only exact and normalized text matches are linked. "
            "Semantic paraphrases and translations may cross splits."
        )
    support = defaultdict(set)
    for row in rows:
        support[row["label"]].add(row["split_group"])
    config = load_label_config(labels)
    selected = [item for item in sorted(config["labels"], key=lambda x: x["id"]) if len(support[item["name"]]) >= 2]
    report["unsupported_classes"] = [item["name"] for item in config["labels"] if item not in selected]
    report["excluded_by_subset"] = {
        k: v for k, v in report["valid"]["by_label"].items() if k in report["unsupported_classes"]
    }
    write_json(output_dir / "quality_report.json", report)
    if len(selected) < 2 or (report["unsupported_classes"] and not allow_subset):
        raise ValueError("Insufficient approved groups for configured classes. See quality_report.json")
    rows = [r for r in rows if len(support[r["label"]]) >= 2]
    parts = split_rows(rows, validation_ratio, seed)
    checks = {}
    for key in ("id", "group_id", "split_group", "text"):
        a, b = ({r[key] for r in part if r.get(key) is not None} for part in parts.values())
        checks[key] = len(a & b)
        if not a.isdisjoint(b):
            raise ValueError(f"Leak across splits: {key}")
    manifest = dict(
        dataset_version=dataset_version,
        seed=seed,
        validation_ratio=validation_ratio,
        source={k: report[k] for k in ("path", "sha256", "approved_csv_sha256", "label_version", "labels_sha256")},
        labels=[dict(index=i, id=r["id"], name=r["name"]) for i, r in enumerate(selected)],
        overlap=checks,
    )
    for name, part in parts.items():
        target = output_dir / f"{name}.jsonl"
        write_rows(target, part)
        manifest[name] = {
            **distribution(part),
            "sha256": sha256_file(target),
            "ids": [r["id"] for r in part],
            "groups": [r["split_group"] for r in part],
        }
    write_json(output_dir / "split_manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", dest="path", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--validation-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--dataset-version", default="prototype_v1")
    parser.add_argument(
        "--allow-subset", action="store_true", help="Use only classes with at least two independent groups"
    )
    parser.add_argument("--approved-sha256", help="Explicit human confirmation of final_label for this exact CSV only")
    logging.basicConfig(level=logging.INFO)
    result = prepare(**vars(parser.parse_args()))
    logging.info("Split counts: %s", {s: result[s]["count"] for s in SPLITS})
