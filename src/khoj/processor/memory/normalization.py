"""Deterministic topic spelling, independent of models and semantic classification."""

import unicodedata


def normalize_topic_name(name: str) -> tuple[str, str]:
    if not isinstance(name, str):
        raise ValueError("Topic name must be a string")
    display = " ".join(unicodedata.normalize("NFKC", name).split())
    normalized = display.casefold()
    if not normalized or "/" in normalized or any(unicodedata.category(c).startswith("C") for c in normalized):
        raise ValueError("Topic name must be nonempty and cannot contain slash or control characters")
    if len(display) > 200 or len(normalized) > 200:
        raise ValueError("Topic name exceeds 200 characters")
    return display, normalized


def normalize_topic_path(path: str) -> tuple[str, ...]:
    if not isinstance(path, str) or not 1 <= len(path.split("/")) <= 3:
        raise ValueError("Topic path must contain 1..3 nonempty levels")
    return tuple(normalize_topic_name(part)[0] for part in path.split("/"))
