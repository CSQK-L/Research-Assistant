import csv
import hashlib
import json
import re
from pathlib import Path

import pytest
import yaml

from scripts.intent import massive_export, prepare_massive
from scripts.intent.prepare_massive import main

CONFIG = Path(__file__).resolve().parents[2] / "data" / "intent" / "mappings"
LOCALES = ("en-US", "zh-CN")
TEXT = {"en-US": '=weather, "today"\nURL https://example.com', "zh-CN": '今天的天气，"怎么样"\n第二行'}
RESULTS = ("auto_labeled", "needs_review", "sampled_other", "excluded_samples")


def inputs(path, reverse=False):
    path.mkdir(exist_ok=True)
    groups = [
        ("greet", "train", "general_greet"),
        ("fact", "train", "qa_factoid"),
        ("light-a", "train", "iot_hue_lighton"),
        ("light-b", "train", "iot_hue_lighton"),
        ("light-c", "train", "iot_hue_lighton"),
        ("light-d", "dev", "iot_hue_lighton"),
        ("light-e", "test", "iot_hue_lighton"),
        ("play", "train", "play_music"),
        ("discard", "test", "email_addcontact"),
        ("greet-2", "train", "general_greet"),
        ("greet-3", "dev", "general_greet"),
        ("fact-2", "test", "qa_factoid"),
    ]
    for locale in LOCALES:
        rows = [
            dict(
                id=key,
                partition=split,
                intent=intent,
                locale=locale,
                utt=TEXT[locale],
                scenario=intent.split("_")[0],
                annot_utt="different",
            )
            for key, split, intent in (reversed(groups) if reverse else groups)
        ]
        write_rows(path / f"{locale}.jsonl", rows)


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture
def case(tmp_path):
    raw = tmp_path / "raw"
    output = tmp_path / "output"
    reports = tmp_path / "reports"
    inputs(raw)
    mapping = yaml.safe_load((CONFIG / "massive_to_khoj.yaml").read_text())
    mapping["mappings"]["email_addcontact"] = {"strategy": "discard", "reason": "Fixture exclusion"}
    mapping["mappings"]["play_music"]["max_train_groups"] = 0
    path = tmp_path / "mapping.yaml"
    path.write_text(yaml.safe_dump(mapping))
    args = [
        "--input-dir",
        str(raw),
        "--output-dir",
        str(output),
        "--report-dir",
        str(reports),
        "--mapping",
        str(path),
        "--max-other-train-groups",
        "1",
        "--direct-review-groups",
        "1",
    ]
    return raw, output, reports, args


def test_full_pipeline(case):
    raw, output, reports, args = case
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.iterdir()}
    assert main(args + ["--dry-run"]) == 0
    assert not output.exists() and not reports.exists()
    assert main(args) == 0
    direct, review, other, excluded = (read_rows(output / f"{name}.jsonl") for name in RESULTS)
    assert [len(rows) for rows in (direct, review, other, excluded)] == [6, 4, 8, 6]
    assert {row["suggested_label_id"] for row in direct} == {0}
    assert all(row["candidate_labels"] == ["general", "online"] and row["suggested_label"] is None for row in review)
    assert {row["suggested_label_id"] for row in other} == {10}
    assert {
        row["group_id"] for row in other if row["original_split"] == "train" and row["original_intent"] == "play_music"
    } == {"massive:play"}
    assert {row["original_split"] for row in other} == {"train", "dev", "test"}
    assert {row["exclusion_reason"] for row in excluded if row["status"] == "discarded"} == {"Fixture exclusion"}
    assert {row["status"] for row in excluded} == {"discarded", "excluded_by_sampling"}
    assert {row["status"] for row in other} == {"sampled_other"}
    all_rows = direct + review + other + excluded
    assert len({row["id"] for row in all_rows}) == 24
    for row in all_rows:
        assert row["text"] == TEXT[row["locale"]]
        assert row["id"] == f"massive:{row['locale']}:{row['original_id']}"
        assert row["group_id"] == f"massive:{row['original_id']}"
        assert row["final_label"] is None and row["final_label_id"] is None and not row["reviewed"]
    assert all(len(rows) % 2 == 0 for rows in (direct, review, other, excluded))
    for split, count in {"train": 8, "dev": 4, "test": 4}.items():
        path = output / "review" / f"{split}_review.csv"
        assert path.read_bytes().startswith(b"\xef\xbb\xbf")
        csv_rows = read_csv(path)
        assert len(csv_rows) == count
        for en, zh in zip(csv_rows[::2], csv_rows[1::2]):
            assert en["group_id"] == zh["group_id"]
            assert en["text"] == "'" + TEXT["en-US"]
            assert zh["text"] == TEXT["zh-CN"]
        assert all(row["original_split"] == split and row["reviewed"] == "false" for row in csv_rows)
        assert all(not row["final_label"] and not row["reviewer"] and not row["annotation_reason"] for row in csv_rows)
        assert all(isinstance(json.loads(row["candidate_labels"]), list) for row in csv_rows)
    report = json.loads((reports / "massive_prelabel_report.json").read_text())
    assert report["counts"] == {"raw": 24, "valid": 24, "invalid": 0, "unlabeled_excluded": 0}
    assert all(report["integrity"].values())
    assert hashes == {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.iterdir()}


def test_sampling_is_stable_and_honors_zero(case):
    raw, output, _, args = case
    assert main(args + ["--seed", "13"]) == 0
    result_bytes = {p.name: p.read_bytes() for p in output.glob("*.jsonl")}
    inputs(raw, reverse=True)
    assert main(args + ["--overwrite", "--seed", "13", "--locales", "zh-CN", "en-US"]) == 0
    assert result_bytes == {p.name: p.read_bytes() for p in output.glob("*.jsonl")}
    assert main(args + ["--overwrite", "--max-other-train-groups", "0"]) == 0
    assert {row["original_split"] for row in read_rows(output / "sampled_other.jsonl")} == {"dev", "test"}


def test_rule_override_applies_before_default(case):
    _, output, _, args = case
    quota = args.index("--max-other-train-groups")
    del args[quota : quota + 2]
    assert main(args) == 0
    other = read_rows(output / "sampled_other.jsonl")
    assert len(other) == 10
    assert all(row["original_intent"] != "play_music" for row in other)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("intent", "unknown", "unknown intent"),
        ("intent", 12, "string intent"),
        ("utt", " ", "empty"),
        ("id", "greet", "duplicate sample ID"),
        ("partition", "train", "group.*inconsistent"),
        ("intent", "calendar_set", "group.*inconsistent"),
        ("locale", "en-US", "locale"),
    ],
)
def test_invalid_records_stop_before_writing(case, caplog, field, value, error):
    raw, output, reports, args = case
    path = raw / "zh-CN.jsonl"
    rows = read_rows(path)
    rows[5][field] = value
    write_rows(path, rows)
    assert main(args) == 1
    assert "zh-CN.jsonl:6" in caplog.text
    assert re.search(error, caplog.text)
    assert not output.exists() and not reports.exists()


def test_bad_json_includes_file_and_line(case, caplog):
    raw, output, _, args = case
    with (raw / "en-US.jsonl").open("a") as stream:
        stream.write("{bad}\n")
    assert main(args) == 1
    assert "en-US.jsonl:13" in caplog.text and "invalid JSON" in caplog.text
    assert not output.exists()


@pytest.mark.parametrize(
    ("line", "error"),
    [
        (" ", "invalid JSON"),
        ('{"locale":"en-US","partition":"unlabeled"}', "string id"),
        (
            '{"locale":"en-US","partition":"unlabeled","id":"greet","utt":"hello","scenario":"general"}',
            "duplicate sample ID",
        ),
        (
            '{"locale":"en-US","partition":"train","id":"new","utt":"hello","scenario":"general",'
            '"intent":"general_greet","extra":NaN}',
            "invalid JSON",
        ),
    ],
)
def test_strict_jsonl_validation_also_applies_to_unlabeled_rows(case, caplog, line, error):
    raw, output, reports, args = case
    with (raw / "en-US.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(line + "\n")
    assert main(args) == 1
    assert "en-US.jsonl:13" in caplog.text and error in caplog.text
    assert not output.exists() and not reports.exists()


def test_missing_translation_and_unlabeled_are_reported(case):
    raw, output, reports, args = case
    path = raw / "zh-CN.jsonl"
    unlabeled = {"locale": "zh-CN", "partition": "test_unlabeled", "id": "new", "scenario": "general", "utt": "你好"}
    write_rows(path, read_rows(path)[1:] + [unlabeled])
    assert main(args) == 0
    report = json.loads((reports / "massive_prelabel_report.json").read_text())
    assert report["counts"] == {"raw": 24, "valid": 23, "invalid": 0, "unlabeled_excluded": 1}
    assert report["groups"]["missing_locale_counts"] == {"zh-CN": 1}
    assert sum(len(read_rows(output / f"{name}.jsonl")) for name in RESULTS) == 23


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("final_label", "general"),
        ("reviewed", "true"),
        ("annotation_reason", "Checked"),
        ("reviewer", "Reviewer"),
        ("text", "Edited metadata"),
    ],
)
def test_export_protects_existing_reviews(case, field, value):
    _, output, _, args = case
    assert main(args) == 0
    assert main(args) == 1
    path = output / "review" / "train_review.csv"
    rows = read_csv(path)
    rows[0][field] = value
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    human_version = path.read_bytes()
    assert main(args + ["--overwrite"]) == 1
    assert path.read_bytes() == human_version


def test_config_error_does_not_write_outputs(case):
    _, output, reports, args = case
    path = Path(args[args.index("--mapping") + 1])
    with path.open("a") as stream:
        stream.write("\nschema_version: 1\n")
    assert main(args) == 1
    assert not output.exists() and not reports.exists()


def test_overwrite_rejects_review_saved_during_preflight(case, monkeypatch):
    _, output, _, args = case
    assert main(args) == 0
    path = output / "review" / "train_review.csv"
    edited = path.read_bytes().replace(b"false", b"true", 1)
    original_verifier = massive_export._review_is_unedited

    def verify_then_save(review_path, digest):
        unedited = original_verifier(review_path, digest)
        if review_path == path:
            review_path.write_bytes(edited)
        return unedited

    monkeypatch.setattr(massive_export, "_review_is_unedited", verify_then_save)
    assert main(args + ["--overwrite"]) == 1
    assert path.read_bytes() == edited


def test_new_output_dir_alone_creates_an_independent_batch(case, tmp_path, monkeypatch):
    _, _, reports, args = case
    assert main(args) == 0
    prior_report = reports / massive_export.REPORT_NAME
    before = prior_report.read_bytes()
    monkeypatch.setattr(prepare_massive, "DEFAULT_DATA", tmp_path)
    args[args.index("--output-dir") + 1] = str(tmp_path / "alternate")
    pos = args.index("--report-dir")
    del args[pos : pos + 2]
    assert main(args) == 0
    assert (tmp_path / "alternate" / "reports" / massive_export.REPORT_NAME).is_file()
    assert prior_report.read_bytes() == before
