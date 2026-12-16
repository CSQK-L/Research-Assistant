"""Summarize prelabel candidates and enforce dataset integrity invariants."""

from collections import Counter
from pathlib import Path
from typing import Any

from .massive_data import sha256_file
from .schemas import OUTPUT_BY_STATUS, SPLITS, STRATEGIES, MassiveInput, PrelabeledSample


def _integrity(inputs: MassiveInput, samples: list[PrelabeledSample]) -> dict[str, bool]:
    originals = {record.id: record for record in inputs.records}
    outputs = {sample.id: sample for sample in samples}
    same_ids = originals.keys() == outputs.keys()
    group_decisions = {}
    for sample in samples:
        group_decisions.setdefault(sample.group_id, set()).add(
            (sample.original_split, sample.original_intent, sample.status, sample.review_required)
        )
    checks = {
        "counts_conserved": (
            inputs.raw_count == len(inputs.records) + sum(inputs.unlabeled.values())
            and len(inputs.records) == sum(sample.status in OUTPUT_BY_STATUS for sample in samples)
            and same_ids
        ),
        "unique_sample_ids": len(outputs) == len(samples) and len(originals) == len(inputs.records),
        "original_text_preserved": same_ids and all(sample.text == originals[sample.id].text for sample in samples),
        "original_splits_preserved": same_ids
        and all(sample.original_split == originals[sample.id].partition for sample in samples),
        "group_splits_and_intents_consistent": all(
            len({decision[:2] for decision in decisions}) == 1 for decisions in group_decisions.values()
        ),
        "group_sampling_consistent": all(len(decisions) == 1 for decisions in group_decisions.values()),
        "all_statuses_processed": all(sample.status in OUTPUT_BY_STATUS for sample in samples),
        "no_unknown_intents": same_ids
        and all(sample.original_intent == originals[sample.id].intent for sample in samples),
        "no_final_labels_or_reviews": all(
            sample.final_label is None and sample.final_label_id is None and not sample.reviewed for sample in samples
        ),
        "inputs_unchanged": all(sha256_file(path) == digest for path, digest in inputs.hashes.items()),
    }
    failures = [name for name, passed in checks.items() if not passed]
    if failures:
        raise ValueError(f"integrity checks failed: {', '.join(failures)}")
    return checks


def build_report(
    inputs: MassiveInput,
    samples: list[PrelabeledSample],
    labels: dict[str, Any],
    inventory: dict[str, Any],
    mapping: dict[str, Any],
    paths: dict[str, Path],
    locales: list[str],
    seed: int,
    other_quotas: dict[str, int],
    direct_quotas: dict[str, int],
) -> dict[str, Any]:
    integrity = _integrity(inputs, samples)
    intent_distribution = {
        intent: {
            "total": 0,
            "strategy": rule["strategy"],
            "by_locale": dict.fromkeys(locales, 0),
            "by_split": dict.fromkeys(SPLITS, 0),
            "by_locale_and_split": {locale: dict.fromkeys(SPLITS, 0) for locale in locales},
        }
        for intent, rule in mapping["mappings"].items()
    }
    strategies = {
        strategy: {"original_intents": 0, "input_records": 0, "retained": 0, "excluded": 0} for strategy in STRATEGIES
    }
    for intent in intent_distribution.values():
        strategies[intent["strategy"]]["original_intents"] += 1

    status_counts = Counter(dict.fromkeys(OUTPUT_BY_STATUS, 0))
    files = dict.fromkeys(OUTPUT_BY_STATUS.values(), 0)
    counts_by_locale = dict.fromkeys(locales, 0)
    review_by_locale = dict.fromkeys(locales, 0)
    review_by_split = dict.fromkeys(SPLITS, 0)
    review_by_strategy = dict.fromkeys(STRATEGIES, 0)
    reviewed_groups = set()
    review_candidates = Counter()
    direct_suggestions = Counter()
    direct_train_review = 0
    for sample in samples:
        output = OUTPUT_BY_STATUS[sample.status]
        files[output] += 1
        counts_by_locale[sample.locale] += 1
        status_counts[sample.status] += 1

        intent = intent_distribution[sample.original_intent]
        intent["total"] += 1
        intent["by_locale"][sample.locale] += 1
        intent["by_split"][sample.original_split] += 1
        intent["by_locale_and_split"][sample.locale][sample.original_split] += 1

        strategy = strategies[sample.strategy]
        strategy["input_records"] += 1
        strategy["excluded" if output == "excluded_samples" else "retained"] += 1
        if sample.status == "auto_labeled":
            direct_suggestions[sample.suggested_label] += 1
        if sample.status == "needs_review":
            review_candidates.update(sample.candidate_labels)
        if sample.review_required:
            review_by_locale[sample.locale] += 1
            review_by_split[sample.original_split] += 1
            review_by_strategy[sample.strategy] += 1
            reviewed_groups.add(sample.group_id)
            if sample.strategy == "direct" and sample.original_split == "train":
                direct_train_review += 1

    requested = set(locales)
    missing_groups = {
        group_id: sorted(requested - available)
        for group_id, available in sorted(inputs.group_locales.items())
        if requested - available
    }
    missing_counts = Counter(locale for missing in missing_groups.values() for locale in missing)
    candidates = direct_suggestions.keys() | review_candidates.keys()
    if status_counts["sampled_other"]:
        candidates.add("other")

    return {
        "schema_version": 1,
        "dataset": {
            "name": inventory["dataset"],
            "version": inventory["version"],
            "source": inventory["source"],
            "attribution": inventory.get("attribution"),
            "license": inventory.get("license"),
        },
        "label_version": labels["label_version"],
        "mapping_version": mapping["mapping_version"],
        "locales": locales,
        "seed": seed,
        "sampling": {
            "other_train_groups_by_intent": other_quotas,
            "direct_train_review_groups_by_intent": direct_quotas,
        },
        "inputs": {locale: {"path": str(path), "sha256": inputs.hashes[path]} for locale, path in paths.items()},
        "counts": {
            "raw": inputs.raw_count,
            "valid": len(samples),
            "invalid": 0,
            "unlabeled_excluded": sum(inputs.unlabeled.values()),
        },
        "unlabeled_excluded_by_locale": inputs.unlabeled,
        "counts_by_locale": counts_by_locale,
        "original_intents": intent_distribution,
        "strategies": strategies,
        "status_counts": status_counts,
        "file_counts": files,
        "candidate_distribution": {
            "direct_suggested_labels": direct_suggestions,
            "other_candidates": status_counts["sampled_other"],
            "review_samples": status_counts["needs_review"],
            "review_candidate_frequencies": review_candidates,
            "labels_without_candidates": sorted({item["name"] for item in labels["labels"]} - candidates),
        },
        "review": {
            "total": sum(review_by_split.values()),
            "by_split": review_by_split,
            "by_locale": review_by_locale,
            "by_strategy": review_by_strategy,
            "direct_train_spot_check": direct_train_review,
            "distinct_groups": len(reviewed_groups),
        },
        "groups": {
            "total": len(inputs.group_locales),
            "missing_groups": missing_groups,
            "missing_locale_counts": missing_counts,
        },
        "integrity": integrity,
    }
