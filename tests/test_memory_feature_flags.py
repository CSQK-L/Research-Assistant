"""Memory flags are pure configuration; chat and document retrieval stay frozen."""

import os
import subprocess
import sys

import pytest

from khoj.processor.memory.config import load_memory_config
from khoj.processor.memory.contracts import MemoryPipeline, MemoryReranker, MemoryRetrievalMode


@pytest.fixture(autouse=True)
def clear_memory_flags(monkeypatch):
    for key in list(os.environ):
        if key.startswith("KHOJ_MEMORY_"):
            monkeypatch.delenv(key)


def test_defaults():
    config = load_memory_config()
    assert config.pipeline == MemoryPipeline.LEGACY
    assert config.retrieval_mode == MemoryRetrievalMode.VECTOR
    assert config.reranker == MemoryReranker.RULES
    assert config.index_strict is False
    assert config.observability is True


@pytest.mark.parametrize("value", ["legacy", "topic"])
def test_pipeline_parsing(monkeypatch, value):
    monkeypatch.setenv("KHOJ_MEMORY_PIPELINE", value)
    config = load_memory_config()
    assert config.pipeline.value == value
    if value == "topic":
        with pytest.raises(NotImplementedError, match="not implemented"):
            config.require_available_pipeline()
    else:
        config.require_available_pipeline()


@pytest.mark.parametrize("value", ["vector", "bm25", "hybrid"])
def test_memory_retrieval_modes(monkeypatch, value):
    monkeypatch.setenv("KHOJ_MEMORY_RETRIEVAL_MODE", value)
    assert load_memory_config().retrieval_mode.value == value


@pytest.mark.parametrize("value", ["rules", "model"])
def test_reranker_modes(monkeypatch, value):
    monkeypatch.setenv("KHOJ_MEMORY_RERANKER", value)
    assert load_memory_config().reranker.value == value


@pytest.mark.parametrize("key", ["PIPELINE", "RETRIEVAL_MODE", "RERANKER", "INDEX_STRICT", "OBSERVABILITY"])
def test_invalid_flags(monkeypatch, key):
    monkeypatch.setenv(f"KHOJ_MEMORY_{key}", "not-valid")
    with pytest.raises(ValueError, match=f"KHOJ_MEMORY_{key}"):
        load_memory_config()


@pytest.mark.parametrize(
    "value,expected",
    [
        ("true", True),
        ("false", False),
        ("1", True),
        ("0", False),
        ("yes", True),
        ("no", False),
        ("on", True),
        ("off", False),
        (" FALSE ", False),
    ],
)
def test_boolean_parsing(monkeypatch, value, expected):
    monkeypatch.setenv("KHOJ_MEMORY_INDEX_STRICT", value)
    monkeypatch.setenv("KHOJ_MEMORY_OBSERVABILITY", value)
    assert load_memory_config().index_strict is expected
    assert load_memory_config().observability is expected


def test_configs_are_independent(monkeypatch):
    from khoj.search_type.retrieval_config import resolve_retrieval_mode

    monkeypatch.setenv("KHOJ_RETRIEVAL_MODE", "hybrid")
    assert load_memory_config().retrieval_mode == MemoryRetrievalMode.VECTOR
    monkeypatch.setenv("KHOJ_MEMORY_RETRIEVAL_MODE", "bm25")
    assert resolve_retrieval_mode().value == "hybrid"
    monkeypatch.setenv("KHOJ_RETRIEVAL_MODE", "vector")
    assert load_memory_config().retrieval_mode == MemoryRetrievalMode.BM25


def test_import_and_loading_need_no_django_or_network():
    code = """
import sys
class RejectExternal:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith(('django', 'khoj.database', 'openai', 'requests', 'httpx')):
            raise AssertionError('Side effect dependency: ' + fullname)
sys.meta_path.insert(0, RejectExternal())
from khoj.processor.memory.config import load_memory_config
assert load_memory_config().pipeline.value == 'legacy'
"""
    completed = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert completed.returncode == 0, completed.stderr
