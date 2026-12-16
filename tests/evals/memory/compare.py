"""Strict paired comparison: python -m tests.evals.memory.compare LEFT RIGHT."""

import argparse
import json
from pathlib import Path


METRICS = (
    "evidence_recall_at_5",
    "evidence_recall_at_10",
    "all_evidence_at_5",
    "all_evidence_at_10",
    "answer_score",
    "retrieval_ms",
    "memory_tokens",
    "candidate_count",
)


def summarize(rows):
    summary = {}
    for key in METRICS:
        values = [row[key] for row in rows if row.get(key) is not None]
        summary[key] = {
            "mean": sum(values) / len(values) if values else None,
            "scored": len(values),
            "not_scored": len(rows) - len(values),
        }
    scored = [
        r["answer_score"]
        for r in rows
        if r.get("answer_metric") == "mcq_accuracy" and r.get("answer_score") is not None
    ]
    summary["accuracy"] = {
        "correct": sum(scored),
        "scorable": len(scored),
        "accuracy": sum(scored) / len(scored) if scored else None,
        "unparseable": sum(bool(r.get("unparseable_answer")) for r in rows),
    }
    return summary


def compare_runs(left, right):
    # Predictions and variant must differ in a real A/B; every other declared
    # experimental parameter (including corpus and weights hashes) must match.
    ignored = {"variant", "predictions_sha256"}
    lc = {k: v for k, v in left["config"].items() if k not in ignored}
    rc = {k: v for k, v in right["config"].items() if k not in ignored}
    if lc != rc:
        raise ValueError("Unpaired experiment configuration: dataset/phase/top-k/corpus/model parameters differ")
    for key in ("dataset", "phase", "top_k", "seed"):
        if key not in lc:
            raise ValueError(f"Missing comparison config: {key}")
    if lc.get("dry_run"):
        raise ValueError("Dry-run manifests are not scored experiments")
    maps = []
    for run in (left, right):
        rows = run["cases"]
        indexed = {r["case_id"]: r for r in rows}
        if not rows or len(indexed) != len(rows):
            raise ValueError("Empty or duplicate case IDs")
        if any(r.get("status", "ok") != "ok" for r in rows):
            raise ValueError("Cannot compare dry-run, failed or unsupported cases")
        if any(r["dataset"] != lc["dataset"] for r in rows):
            raise ValueError("Row dataset differs from manifest")
        for row in rows:
            if (
                "phase" in row
                and row["phase"] != lc["phase"]
                or "variant" in row
                and row["variant"] != run["config"].get("variant")
            ):
                raise ValueError("Row phase/variant differs from manifest")
        maps.append(indexed)
    a, b = maps
    if a.keys() != b.keys():
        raise ValueError("Unpaired case IDs")
    paired = {}
    for key in METRICS:
        ids = [cid for cid in a if a[cid].get(key) is not None and b[cid].get(key) is not None]
        paired[key] = {
            "scored_pairs": len(ids),
            "mean_delta": (sum(b[cid][key] - a[cid][key] for cid in ids) / len(ids) if ids else None),
        }
    primary = "answer_score" if lc["dataset"] == "personamem-v2" else "evidence_recall_at_10"
    improved, regressed, changes = [], [], []
    for cid in sorted(a):
        deltas = {k: b[cid][k] - a[cid][k] for k in METRICS if a[cid].get(k) is not None and b[cid].get(k) is not None}
        delta = deltas.get(primary)
        if any(deltas.get(k, 0) > 0 for k in METRICS[:5]):
            improved.append(cid)
        if any(deltas.get(k, 0) < 0 for k in METRICS[:5]):
            regressed.append(cid)
        # Also retain changes to secondary metrics for per-question review.
        if any(deltas.get(k, 0) != 0 for k in METRICS[:5]):
            changes.append({"case_id": cid, "deltas": deltas})
    return {
        "left_variant": left["config"].get("variant"),
        "right_variant": right["config"].get("variant"),
        "left": summarize(left["cases"]),
        "right": summarize(right["cases"]),
        "paired": paired,
        "primary_metric": primary,
        "improved": improved,
        "regressed": regressed,
        "changes": changes,
    }


def load_run(path):
    path = Path(path)
    manifest = json.loads(path.with_suffix(".manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if [r["case_id"] for r in rows] != manifest["case_ids"]:
        raise ValueError("Result case IDs/order do not match manifest")
    return {"config": manifest["config"], "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left")
    parser.add_argument("right")
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    try:
        result = compare_runs(load_run(args.left), load_run(args.right))
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"Comparison refused: {exc}\n")
    content = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    else:
        print(content, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
