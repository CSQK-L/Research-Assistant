"""Apply rule-based Khoj prelabels to an offline copy of MASSIVE."""

import argparse
import json
import logging
import random
import sys
from collections import defaultdict
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.intent.mapping_loader import (  # noqa: E402
    Config,
    load_label_config,
    load_mapping_config,
    load_massive_intents,
    nonnegative_int,
    validate_mapping_config,
)
from scripts.intent.massive_data import load_massive_records, sha256_file  # noqa: E402
from scripts.intent.massive_export import export_results  # noqa: E402
from scripts.intent.massive_report import build_report  # noqa: E402
from scripts.intent.schemas import LOCALES, MassiveRecord, PrelabeledSample  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA = ROOT / "data" / "intent"
DEFAULT_CONFIG = DEFAULT_DATA / "mappings"
DEFAULT_INPUT = ROOT / "intend_model" / "data" / "raw" / "1.1" / "data"
LOG = logging.getLogger(__name__)

INITIAL_STATUS = {
    "direct": "auto_labeled",
    "review": "needs_review",
    "sample_other": "pending_sampling",
    "discard": "discarded",
}


def prepare_sample(record: MassiveRecord, mapping: Config, label_to_id: dict[str, int]) -> PrelabeledSample:
    rule = mapping["mappings"][record.intent]
    strategy = rule["strategy"]
    suggested = rule.get("target")
    candidates = [suggested] if suggested is not None else list(rule.get("candidates", []))
    return PrelabeledSample(
        id=record.id,
        original_id=record.original_id,
        group_id=record.group_id,
        text=record.text,
        locale=record.locale,
        scenario=record.scenario,
        annotated_text=record.annotated_text,
        original_intent=record.intent,
        original_split=record.partition,
        strategy=strategy,
        mapping_reason=rule["reason"],
        mapping_version=mapping["mapping_version"],
        status=INITIAL_STATUS[strategy],
        candidate_labels=candidates,
        suggested_label=suggested,
        suggested_label_id=label_to_id[suggested] if suggested is not None else None,
        exclusion_reason=rule["reason"] if strategy == "discard" else None,
    )


def _select_groups(samples: list[PrelabeledSample], strategy: str, quotas: dict[str, int], seed: int) -> set[str]:
    groups: dict[str, set[str]] = defaultdict(set)
    for sample in samples:
        if sample.original_split == "train" and sample.strategy == strategy:
            groups[sample.original_intent].add(sample.group_id)

    selected = set()
    for intent, group_ids in sorted(groups.items()):
        population = sorted(group_ids)
        # An intent's selection remains stable when another intent's quota changes.
        rng = random.Random(f"{seed}:{strategy}:{intent}")
        selected.update(rng.sample(population, min(quotas[intent], len(population))))
    return selected


def apply_sampling(
    samples: list[PrelabeledSample], seed: int, other_quotas: dict[str, int], direct_quotas: dict[str, int]
) -> None:
    other_groups = _select_groups(samples, "sample_other", other_quotas, seed)
    direct_groups = _select_groups(samples, "direct", direct_quotas, seed)
    for sample in samples:
        in_train = sample.original_split == "train"
        if sample.strategy == "sample_other":
            if in_train and sample.group_id not in other_groups:
                sample.status = "excluded_by_sampling"
                sample.exclusion_reason = "Training group not selected within the intent quota"
            else:
                sample.status = "sampled_other"
                sample.retention_reason = (
                    "Selected training group" if in_train else f"All {sample.original_split} groups retained"
                )
                sample.review_required = True
        elif sample.strategy == "direct":
            sample.review_required = not in_train or sample.group_id in direct_groups
        elif sample.strategy == "review":
            sample.review_required = True


def _group_limit(value: str) -> int:
    try:
        return nonnegative_int(int(value), "sampling quota")
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT, help="Directory containing locale JSONL files")
    parser.add_argument("--labels", type=Path, default=DEFAULT_CONFIG / "labels.json", help="Khoj label JSON")
    parser.add_argument(
        "--original-intents", type=Path, default=DEFAULT_CONFIG / "massive_intents.json", help="MASSIVE intent JSON"
    )
    parser.add_argument(
        "--mapping", type=Path, default=DEFAULT_CONFIG / "massive_to_khoj.yaml", help="MASSIVE-to-Khoj YAML"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=DEFAULT_DATA / "annotations", help="JSONL and review CSV destination"
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        help="Audit report destination; custom output directories default to a reports subdirectory",
    )
    parser.add_argument(
        "--locales", nargs="+", choices=LOCALES, help="Override the locales in the mapping configuration"
    )
    parser.add_argument("--seed", type=int, help="Override the configured random seed")
    parser.add_argument(
        "--max-other-train-groups", type=_group_limit, help="Override all per-intent Other training quotas"
    )
    parser.add_argument(
        "--direct-review-groups", type=_group_limit, help="Override the per-intent Direct training review quota"
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--validate-config", action="store_true", help="Validate only the three configuration files")
    modes.add_argument("--dry-run", action="store_true", help="Calculate and print the report without writing files")
    parser.add_argument("--overwrite", action="store_true", help="Replace generated files if review CSVs are unedited")
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> None:
    config_paths = {
        "labels": args.labels.resolve(),
        "original_intents": args.original_intents.resolve(),
        "mapping": args.mapping.resolve(),
    }
    config_hashes = {key: sha256_file(path) for key, path in config_paths.items()}
    labels = load_label_config(config_paths["labels"])
    inventory = load_massive_intents(config_paths["original_intents"])
    mapping = load_mapping_config(config_paths["mapping"])
    validate_mapping_config(labels, inventory, mapping)
    if any(sha256_file(path) != config_hashes[key] for key, path in config_paths.items()):
        raise ValueError("configuration changed during validation; rerun with a stable copy")
    if args.validate_config:
        LOG.info("Validated %d Khoj labels and %d MASSIVE mappings", len(labels["labels"]), len(mapping["mappings"]))
        return

    defaults = mapping["defaults"]
    locales = args.locales if args.locales is not None else mapping["dataset"]["locales"]
    if len(set(locales)) != len(locales):
        raise ValueError("--locales must not contain duplicate locales")
    locales = sorted(locales)
    seed = args.seed if args.seed is not None else defaults["random_seed"]
    direct_limit = (
        args.direct_review_groups
        if args.direct_review_groups is not None
        else defaults["direct_train_review_groups_per_intent"]
    )
    other_quotas = {}
    direct_quotas = {}
    for intent, rule in mapping["mappings"].items():
        if rule["strategy"] == "sample_other":
            other_quotas[intent] = (
                args.max_other_train_groups
                if args.max_other_train_groups is not None
                else rule.get("max_train_groups", defaults["max_other_train_groups_per_intent"])
            )
        elif rule["strategy"] == "direct":
            direct_quotas[intent] = direct_limit
    paths = {locale: (args.input_dir / f"{locale}.jsonl").resolve() for locale in locales}
    inputs = load_massive_records(paths, set(inventory["intents"]))
    label_to_id = {label["name"]: label["id"] for label in labels["labels"]}
    samples = [prepare_sample(record, mapping, label_to_id) for record in inputs.records]
    samples.sort(key=lambda sample: (sample.original_intent, sample.group_id, sample.locale))
    apply_sampling(samples, seed, other_quotas, direct_quotas)
    report = build_report(
        inputs, samples, labels, inventory, mapping, paths, locales, seed, other_quotas, direct_quotas
    )
    report["configs"] = {key: {"path": str(path), "sha256": config_hashes[key]} for key, path in config_paths.items()}
    if report["groups"]["missing_groups"]:
        LOG.warning("%d groups are missing a requested locale", len(report["groups"]["missing_groups"]))
    if inputs.unlabeled:
        LOG.warning("Excluded explicitly unlabeled records: %s", inputs.unlabeled)
    if args.dry_run:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return
    report_dir = args.report_dir
    if report_dir is None:
        report_root = DEFAULT_DATA if args.output_dir.resolve() == DEFAULT_DATA / "annotations" else args.output_dir
        report_dir = report_root / "reports"
    export_results(
        samples,
        report,
        args.output_dir,
        report_dir,
        args.overwrite,
        set(paths.values()) | set(config_paths.values()),
    )
    LOG.info("Processed %d labeled records; queued %d for review", len(samples), report["review"]["total"])


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    args = _parse_args(argv)
    try:
        run(args)
    except (OSError, ValueError) as error:
        LOG.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
