"""Load and validate the versioned configuration for MASSIVE prelabeling."""

import json
import re
from pathlib import Path
from typing import Any

import yaml
from yaml.constructor import ConstructorError

from .schemas import LOCALES, STRATEGIES

Config = dict[str, Any]
# V1 compatibility constraint. Runtime IDs are always read from labels.json.
V1_LABEL_ORDER = (
    "general",
    "notes",
    "online",
    "webpage",
    "code",
    "image",
    "diagram",
    "automated_task",
    "research",
    "operator",
    "other",
)


class UniqueSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ConstructorError(None, None, "expected a string YAML key", key_node.start_mark)
            if key in result:
                raise ConstructorError(None, None, f"duplicate YAML key {key!r}", key_node.start_mark)
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def unique_json_object(items: list[tuple[str, Any]]) -> Config:
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _read_config(path: Path, *, is_yaml: bool = False) -> Config:
    try:
        text = path.read_text(encoding="utf-8")
        config = (
            yaml.load(text, Loader=UniqueSafeLoader)
            if is_yaml
            else json.loads(text, object_pairs_hook=unique_json_object)
        )
        return _mapping(config, "configuration")
    except (OSError, ValueError, yaml.YAMLError) as error:
        raise ValueError(f"{path}: {error}") from error


def _mapping(value: Any, field: str) -> Config:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be an object")
    return value


def _version(config: Config, field: str) -> str:
    schema = config.get("schema_version")
    if type(schema) is not int or schema != 1:
        raise ValueError("schema_version must be 1")
    value = config.get(field)
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError(f"{field} must be a version string such as 1.0")
    return value


def _string_list(value: Any, field: str, minimum: int) -> list[str]:
    if not isinstance(value, list) or len(value) < minimum:
        raise ValueError(f"{field} must contain at least {minimum if minimum != 2 else 'two'} values")
    if any(not isinstance(item, str) or not item.strip() or item != item.strip() for item in value):
        raise ValueError(f"{field} must contain non-empty strings without surrounding whitespace")
    if len(set(value)) != len(value):
        raise ValueError(f"{field} contains duplicate values")
    return value


def nonnegative_int(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} must be a non-negative integer")
    return value


def load_label_config(path: Path) -> Config:
    config = _read_config(path)
    try:
        _validate_labels(config)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    return config


def _validate_labels(config: Config) -> None:
    _version(config, "label_version")
    if config.get("task_type") != "single_label_classification":
        raise ValueError("task_type must be single_label_classification")
    labels = config.get("labels")
    if not isinstance(labels, list) or len(labels) != len(V1_LABEL_ORDER):
        raise ValueError("labels must contain exactly 11 entries")
    names = set()
    ids = set()
    for label in labels:
        item = _mapping(label, "label entry")
        label_id = nonnegative_int(item.get("id"), "label ID")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("label name must be a non-empty string")
        if name in names:
            raise ValueError(f"duplicate label name {name!r}")
        if label_id in ids:
            raise ValueError(f"duplicate label ID {label_id}")
        description = item.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"label {name!r} requires a description")
        names.add(name)
        ids.add(label_id)
    if ids != set(range(len(labels))):
        raise ValueError("label IDs must be continuous from zero")
    if any(V1_LABEL_ORDER[item["id"]] != item["name"] for item in labels):
        raise ValueError("labels must match the fixed V1 names and IDs, including other")


def load_massive_intents(path: Path) -> Config:
    config = _read_config(path)
    try:
        _validate_inventory(config)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    return config


def _validate_inventory(config: Config) -> None:
    if _version(config, "version") != "1.1" or config.get("dataset") != "massive":
        raise ValueError("intent inventory must describe MASSIVE 1.1")
    source = config.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("intent inventory requires a source")
    intents = _string_list(config.get("intents"), "intents", 0)
    if len(intents) != 60 or any(not re.fullmatch(r"[a-z]+(?:_[a-z]+)+", name) for name in intents):
        raise ValueError("intent inventory must contain 60 explicit MASSIVE names")


def load_mapping_config(path: Path) -> Config:
    return _read_config(path, is_yaml=True)


def _validate_rule(intent: str, value: Any, labels: set[str]) -> None:
    rule = _mapping(value, intent)
    strategy = rule.get("strategy")
    if strategy not in STRATEGIES:
        raise ValueError(f"{intent}: unsupported strategy {strategy!r}")
    reason = rule.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError(f"{intent}: reason must be a non-empty string")

    allowed = {"strategy", "reason"}
    if strategy in ("direct", "sample_other"):
        allowed.add("target")
        target = rule.get("target")
        if not isinstance(target, str) or target not in labels:
            raise ValueError(f"{intent}: target must be a valid Khoj label")
    if strategy == "review":
        allowed.add("candidates")
        candidates = _string_list(rule.get("candidates"), f"{intent}: candidates", 2)
        unknown = set(candidates) - labels
        if unknown:
            raise ValueError(f"{intent}: unknown candidate labels {sorted(unknown)}")
    if strategy == "sample_other":
        allowed.add("max_train_groups")
        if rule["target"] != "other":
            raise ValueError(f"{intent}: sample_other target must be other")
        if "max_train_groups" in rule:
            nonnegative_int(rule["max_train_groups"], f"{intent}: max_train_groups")

    unexpected = rule.keys() - allowed
    if unexpected:
        raise ValueError(f"{intent}: {strategy} does not allow {sorted(unexpected)}")


def validate_mapping_config(label_config: Config, massive_intents: Config, mapping_config: Config) -> None:
    _validate_labels(label_config)
    _validate_inventory(massive_intents)
    _version(mapping_config, "mapping_version")
    dataset = _mapping(mapping_config.get("dataset"), "dataset")
    if dataset.get("name") != massive_intents["dataset"] or dataset.get("version") != massive_intents["version"]:
        raise ValueError("mapping dataset must match the MASSIVE 1.1 intent inventory")
    locales = _string_list(dataset.get("locales"), "dataset.locales", 2)
    if set(locales) != set(LOCALES):
        raise ValueError(f"dataset.locales must contain {', '.join(LOCALES)}")
    defaults = _mapping(mapping_config.get("defaults"), "defaults")
    if type(defaults.get("random_seed")) is not int:
        raise ValueError("defaults.random_seed must be an integer")
    for field in ("max_other_train_groups_per_intent", "direct_train_review_groups_per_intent"):
        nonnegative_int(defaults.get(field), f"defaults.{field}")

    rules = _mapping(mapping_config.get("mappings"), "mappings")
    expected = set(massive_intents["intents"])
    missing, unexpected = expected - rules.keys(), rules.keys() - expected
    if missing or unexpected:
        raise ValueError(f"MASSIVE mapping coverage: missing {sorted(missing)}; unexpected {sorted(unexpected)}")
    labels = {item["name"] for item in label_config["labels"]}
    for intent, rule in rules.items():
        _validate_rule(intent, rule, labels)
