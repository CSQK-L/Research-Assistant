from collections import Counter
from pathlib import Path
import json

import pytest

from scripts.intent.mapping_loader import (
    load_label_config,
    load_mapping_config,
    load_massive_intents,
    validate_mapping_config,
)

CONFIG = Path(__file__).resolve().parents[2] / "data" / "intent" / "mappings"


@pytest.fixture
def configs():
    return (
        load_label_config(CONFIG / "labels.json"),
        load_massive_intents(CONFIG / "massive_intents.json"),
        load_mapping_config(CONFIG / "massive_to_khoj.yaml"),
    )


def test_formal_configs(configs):
    labels, intents, mapping = configs
    validate_mapping_config(*configs)
    assert [item["name"] for item in sorted(labels["labels"], key=lambda item: item["id"])] == (
        "general notes online webpage code image diagram automated_task research operator other".split()
    )
    assert len(intents["intents"]) == 60
    assert Counter(rule["strategy"] for rule in mapping["mappings"].values()) == {
        "direct": 6,
        "review": 22,
        "sample_other": 32,
    }


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("name", "general", "duplicate label name"),
        ("id", 0, "duplicate label ID"),
        ("id", 50, "continuous"),
        ("id", True, "non-negative integer"),
        ("name", "unrecognized", "fixed V1"),
    ],
)
def test_invalid_labels(tmp_path, configs, field, value, error):
    labels, _, _ = configs
    labels["labels"][1][field] = value
    path = tmp_path / "labels.json"
    path.write_text(json.dumps(labels))
    with pytest.raises(ValueError, match=error):
        load_label_config(path)


@pytest.mark.parametrize(
    ("index", "value", "error"),
    [
        (1, "datetime_query", "duplicate"),
        (1, "", "non-empty"),
    ],
)
def test_invalid_inventory(tmp_path, configs, index, value, error):
    _, intents, _ = configs
    intents["intents"][index] = value
    path = tmp_path / "intents.json"
    path.write_text(json.dumps(intents))
    with pytest.raises(ValueError, match=error):
        load_massive_intents(path)


@pytest.mark.parametrize(
    ("intent", "updates", "deletes", "error"),
    [
        ("general_greet", {}, ["target"], "target"),
        ("general_greet", {"target": "missing"}, [], "target"),
        ("general_greet", {"max_train_groups": 1}, [], "max_train_groups"),
        ("general_greet", {"strategy": "unknown"}, [], "strategy"),
        ("qa_factoid", {"candidates": []}, [], "at least two"),
        ("qa_factoid", {"candidates": ["general", "general"]}, [], "duplicate"),
        ("qa_factoid", {"target": "general"}, [], "target"),
        ("iot_hue_lighton", {"target": "general"}, [], "other"),
        ("iot_hue_lighton", {"max_train_groups": -1}, [], "non-negative integer"),
        ("iot_hue_lighton", {"max_train_groups": True}, [], "non-negative integer"),
        ("iot_hue_lighton", {"strategy": "discard"}, ["target", "reason"], "reason"),
    ],
)
def test_invalid_rule(configs, intent, updates, deletes, error):
    rule = configs[2]["mappings"][intent]
    rule.update(updates)
    for key in deletes:
        del rule[key]
    with pytest.raises(ValueError, match=error):
        validate_mapping_config(*configs)


def test_missing_and_extra_intents(configs):
    mappings = configs[2]["mappings"]
    mappings["bogus"] = mappings.pop("qa_factoid")
    with pytest.raises(ValueError, match=r"missing.*qa_factoid.*unexpected.*bogus"):
        validate_mapping_config(*configs)


def test_duplicate_yaml_key(tmp_path):
    path = tmp_path / "mapping.yaml"
    path.write_text("mappings:\n  a: general\n  a: online\n")
    with pytest.raises(ValueError, match="duplicate YAML key.*a"):
        load_mapping_config(path)


def test_yaml_does_not_construct_python_objects(tmp_path):
    path = tmp_path / "mapping.yaml"
    path.write_text("value: !!python/tuple [1, 2]\n")
    with pytest.raises(ValueError, match="constructor"):
        load_mapping_config(path)
