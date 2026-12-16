import hashlib
import json
from pathlib import Path

import pytest

from scripts.intent.prepare_training_data import audit, prepare

LABELS = Path("data/intent/mappings/labels.json")


def test_audit_excludes_invalid_or_unapproved(tmp_path):
    rows = [
        {"label_id": 2},
        {"label": "unknown"},
        {"text": " "},
        {"label_id": 4, "label": "general"},
        {"reviewed": False, "final_label": "other"},
        {"suggested_label": "online"},
        {"original_split": "test"},
        {"text": "same"},
        {"text": "same", "label": "other"},
        {"id": "dup"},
        {"id": "dup"},
        {"reviewed": True, "final_label": ""},
        {"reviewed": True, "final_label": "online"},
    ]
    path = tmp_path / "data.jsonl"
    path.write_text(
        "".join(
            json.dumps({"id": str(i), "text": str(i), "label": "online", **row}) + "\n" for i, row in enumerate(rows)
        )
    )
    valid, report = audit(path, LABELS)
    assert [r["id"] for r in valid] == ["0", "12"]
    assert report["excluded"] == 11
    assert report["reasons"] == dict(
        invalid_label=1,
        empty_text=1,
        label_mismatch=1,
        unreviewed=2,
        non_train=1,
        conflicting_text=2,
        duplicate_id=2,
        missing_label=1,
    )


def test_approval_is_bound_to_csv_and_never_promotes_suggestions(tmp_path):
    p = tmp_path / "train.csv"
    p.write_text(
        "id,text,final_label,suggested_label,reviewed\n1,新闻,online,other,FALSE\n2,天气,,online,FALSE\n",
        encoding="gb18030",
    )
    assert not audit(p, LABELS)[0]
    digest = hashlib.sha256(p.read_bytes()).hexdigest()
    valid, report = audit(p, LABELS, digest)
    assert [(r["text"], r["label_id"]) for r in valid] == [("新闻", 2)]
    assert report["raw_unreviewed"] == 2
    p.write_bytes(p.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA"):
        audit(p, LABELS, digest)


def test_group_split_reproducible_without_mutation(tmp_path):
    p = tmp_path / "train.jsonl"
    rows = [
        dict(id=f"{i}-{lang}", group_id=str(i), locale=lang, label_id=10 if i % 2 else 2, text=f"{i} {lang}")
        for i in range(40)
        for lang in ("zh", "en")
    ]
    rows[0]["text"] = rows[4]["text"]
    rows[5]["parent_id"] = "6-en"
    rows[12]["template_id"] = rows[20]["template_id"] = "abc"
    raw = "".join(json.dumps(r) + "\n" for r in rows)
    p.write_text(raw)
    with pytest.raises(ValueError, match="classes"):
        prepare(p, LABELS, tmp_path / "strict")
    a = prepare(p, LABELS, tmp_path / "a", allow_subset=True)
    b = prepare(p, LABELS, tmp_path / "b", allow_subset=True)
    assert a == b
    assert p.read_text() == raw
    assert [r["id"] for r in a["labels"]] == [2, 10]
    train, val = [
        list(map(json.loads, (tmp_path / "a" / f"{s}.jsonl").read_text().splitlines())) for s in ("train", "validation")
    ]
    assert len(train) + len(val) == 80
    for key in ("text", "group_id", "split_group", "id"):
        assert {r[key] for r in train}.isdisjoint({r[key] for r in val})
    groups = {r["group_id"] for r in train}
    assert len(groups & {"0", "2", "6", "10"}) in (0, 4)


def test_approved_csv_requires_final_name_and_matching_id(tmp_path):
    p = tmp_path / "train.csv"
    p.write_text("id,text,final_label,final_label_id,reviewed\n1,hello,,0,FALSE\n2,world,online,10,FALSE\n")
    valid, report = audit(p, LABELS, hashlib.sha256(p.read_bytes()).hexdigest())
    assert not valid
    assert report["reasons"] == {"missing_label": 1, "label_mismatch": 1}


def test_normalized_duplicates_grouped_without_changing_queries(tmp_path):
    from scripts.intent.prepare_training_data import connect_groups

    rows = [
        dict(id=str(i), text=t, source="unknown") for i, t in enumerate(["No! URL 22", "no url 22", "hello", "HELLO?"])
    ]
    assert connect_groups(rows) == 4
    assert rows[0]["split_group"] == rows[1]["split_group"] != rows[2]["split_group"] == rows[3]["split_group"]
    assert rows[0]["text"] == "No! URL 22"
