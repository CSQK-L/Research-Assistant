"""Read and validate the official string-label MASSIVE JSONL files."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .mapping_loader import unique_json_object
from .schemas import LOCALES, SPLITS, MassiveInput, MassiveRecord

UNLABELED_SPLITS = ("test_unlabeled", "unlabeled")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _text(row: dict[str, Any], field: str) -> str:
    value = row.get(field)
    if not isinstance(value, str):
        raise ValueError(f"expected string {field}")
    if not value.strip():
        raise ValueError(f"empty {field}")
    return value


def _reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant {value!r}")


def _parse_record(row: dict[str, Any], original_id: str, intents: set[str]) -> MassiveRecord | None:
    partition = _text(row, "partition")
    scenario = _text(row, "scenario")
    text = _text(row, "utt")
    annotated_text = row.get("annot_utt")
    if annotated_text is not None and not isinstance(annotated_text, str):
        raise ValueError("annot_utt must be a string or null")
    if partition in UNLABELED_SPLITS:
        if row.get("intent") not in (None, ""):
            raise ValueError("an unlabeled partition contains a nonempty intent")
        return None
    if partition not in SPLITS:
        raise ValueError(f"unsupported partition {partition!r}")
    intent = _text(row, "intent")
    if intent not in intents:
        raise ValueError(f"unknown intent {intent!r}")
    return MassiveRecord(original_id, row["locale"], partition, scenario, intent, text, annotated_text)


def load_massive_records(input_paths: dict[str, Path], intents: set[str]) -> MassiveInput:
    records = []
    hashes = {}
    raw_count = 0
    unlabeled = Counter()
    seen_ids = set()
    group_sources = {}
    group_locales = defaultdict(set)
    for locale, path in sorted(input_paths.items()):
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for line_number, line in enumerate(source, 1):
                digest.update(line)
                raw_count += 1
                try:
                    row = json.loads(
                        line.decode("utf-8"), object_pairs_hook=unique_json_object, parse_constant=_reject_constant
                    )
                    if not isinstance(row, dict):
                        raise ValueError("expected a JSON object")
                    if row.get("locale") != locale or locale not in LOCALES:
                        raise ValueError(f"invalid locale {row.get('locale')!r}; expected {locale!r}")
                    original_id = _text(row, "id")
                    if original_id != original_id.strip():
                        raise ValueError("id must have no surrounding whitespace")
                    identity = (locale, original_id)
                    if identity in seen_ids:
                        raise ValueError(f"duplicate sample ID 'massive:{locale}:{original_id}'")
                    seen_ids.add(identity)
                    record = _parse_record(row, original_id, intents)
                    if record is None:
                        unlabeled[locale] += 1
                        continue
                    expected = (record.partition, record.intent)
                    previous = group_sources.get(record.group_id)
                    if previous is not None and previous[:2] != expected:
                        raise ValueError(
                            f"group {record.group_id!r} has inconsistent split or intent: "
                            f"{expected!r} versus {previous[:2]!r} at {previous[2]}"
                        )
                    group_sources[record.group_id] = (*expected, f"{path}:{line_number}")
                    group_locales[record.group_id].add(locale)
                    records.append(record)
                except json.JSONDecodeError as error:
                    raise ValueError(f"{path}:{line_number}: invalid JSON: {error.msg}") from error
                except ValueError as error:
                    raise ValueError(f"{path}:{line_number}: {error}") from error
        hashes[path] = digest.hexdigest()
    return MassiveInput(records, hashes, raw_count, dict(unlabeled), dict(group_locales))
