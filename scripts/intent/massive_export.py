"""Write generated files and guard review CSVs against replacement."""

import csv
import json
import os
from contextlib import ExitStack, contextmanager
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterator

from .massive_data import sha256_file
from .schemas import OUTPUT_BY_STATUS, REVIEW_COLUMNS, SPLITS, PrelabeledSample

REPORT_NAME = "massive_prelabel_report.json"


def _excel_text(value: str) -> str:
    leading = value.removeprefix("\ufeff").lstrip()
    while leading.startswith("\ufeff"):
        leading = leading[1:].lstrip()
    if value.startswith(("'", "\t", "\r", "\n")) or leading.startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠")):
        return "'" + value
    return value


def _write_review(path: Path, samples: list[PrelabeledSample], split: str) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=REVIEW_COLUMNS)
        writer.writeheader()
        for sample in samples:
            if sample.original_split != split or not sample.review_required:
                continue
            row = {column: getattr(sample, column) for column in REVIEW_COLUMNS}
            row["candidate_labels"] = json.dumps(sample.candidate_labels, ensure_ascii=False)
            row["reviewed"] = "false"
            row["review_required"] = "true"
            writer.writerow(
                {key: _excel_text(value) if isinstance(value, str) else value for key, value in row.items()}
            )


def _review_is_unedited(path: Path, digest: str | None) -> bool:
    if digest is None or sha256_file(path) != digest:
        return False
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != REVIEW_COLUMNS:
            return False
        return all(
            row["reviewed"] == "false"
            and all(row[field] == "" for field in ("final_label", "annotation_reason", "reviewer"))
            for row in reader
        )


def _check_targets(
    targets: dict[str, Path], report_path: Path, overwrite: bool, protected_inputs: set[Path]
) -> dict[Path, str | None]:
    if any(path.is_symlink() or path.resolve() in protected_inputs for path in targets.values()):
        raise ValueError("output targets must not be symlinks or point to protected input/config files")
    existing = [path for path in targets.values() if path.exists()]
    if existing and not overwrite:
        raise ValueError(f"output already exists: {existing[0]}; use a different output and report directory")
    if any(not path.is_file() for path in existing):
        raise ValueError("an existing output target is not a regular file")
    reviews = {name: path for name, path in targets.items() if path.suffix == ".csv" and path in existing}
    verified_reviews = {}
    if reviews:
        if not report_path.exists():
            raise ValueError("cannot verify existing CSVs without their report; use a new output directory")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        manifest = report.get("output_sha256", {}) if isinstance(report, dict) else {}
        for name, path in reviews.items():
            digest = manifest.get(name) if isinstance(manifest, dict) else None
            if not isinstance(digest, str) or not _review_is_unedited(path, digest):
                raise ValueError(f"review CSV was modified or cannot be verified: {path}; use a new output directory")
            # Keep the generated digest so a save after verification cannot become the accepted baseline.
            verified_reviews[path] = digest
    snapshots = dict.fromkeys(targets.values())
    for path in existing:
        snapshots[path] = verified_reviews[path] if path in verified_reviews else sha256_file(path)
    return snapshots


@contextmanager
def _lock_directory(directory: Path) -> Iterator[None]:
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / ".massive_prelabel.lock"
    try:
        with lock.open("x", encoding="utf-8") as stream:
            stream.write(f"{os.getpid()}\n")
    except FileExistsError as error:
        raise ValueError(f"output directory is locked by another run: {directory}") from error
    try:
        yield
    finally:
        lock.unlink()


def _publish(staged: dict[Path, Path], snapshots: dict[Path, str | None]) -> None:
    backups = {}
    for target, temporary in staged.items():
        expected = snapshots[target]
        if target.is_symlink() or (target.exists() and sha256_file(target) != expected):
            raise ValueError(f"output changed during generation: {target}; use a new output directory")
        if expected is not None:
            backup = temporary.with_suffix(".previous")
            os.link(target, backup)
            backups[target] = backup

    published = []
    try:
        for target, temporary in staged.items():
            if target in backups:
                temporary.replace(target)
            else:
                os.link(temporary, target)
            published.append(target)
    except (OSError, KeyboardInterrupt):
        for target in reversed(published):
            if target in backups:
                backups[target].replace(target)
            else:
                target.unlink()
        raise


def export_results(
    samples: list[PrelabeledSample],
    report: dict[str, Any],
    output_dir: Path,
    report_dir: Path,
    overwrite: bool,
    protected_inputs: set[Path],
) -> None:
    output_dir, report_dir = output_dir.resolve(), report_dir.resolve()
    output_names = tuple(dict.fromkeys(OUTPUT_BY_STATUS.values()))
    targets = {f"{name}.jsonl": output_dir / f"{name}.jsonl" for name in output_names}
    for split in SPLITS:
        name = f"review/{split}_review.csv"
        targets[name] = output_dir / name
    report_path = report_dir / REPORT_NAME
    targets[REPORT_NAME] = report_path

    with ExitStack() as stack:
        for directory in sorted({output_dir, report_dir}):
            stack.enter_context(_lock_directory(directory))
        snapshots = _check_targets(targets, report_path, overwrite, protected_inputs)
        workspaces = {}
        for parent in sorted({path.parent for path in targets.values()}):
            parent.mkdir(parents=True, exist_ok=True)
            workspaces[parent] = Path(stack.enter_context(TemporaryDirectory(prefix=".massive-", dir=parent)))

        staged = {path: workspaces[path.parent] / path.name for path in targets.values()}
        with ExitStack() as streams:
            outputs = {
                name: streams.enter_context(staged[targets[f"{name}.jsonl"]].open("w", encoding="utf-8"))
                for name in output_names
            }
            for sample in samples:
                output = outputs[OUTPUT_BY_STATUS[sample.status]]
                output.write(json.dumps(asdict(sample), ensure_ascii=False) + "\n")
        for split in SPLITS:
            _write_review(staged[targets[f"review/{split}_review.csv"]], samples, split)
        report["output_sha256"] = {
            name: sha256_file(staged[path]) for name, path in targets.items() if path != report_path
        }
        staged[report_path].write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        _publish(staged, snapshots)
