"""Measure CPU loading, first request, warm single requests and batch throughput."""

import argparse
import logging
import platform
import random
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import psutil
import torch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from khoj.processor.intent.classifier import IntentClassifier
from scripts.intent.prepare_training_data import read_rows, write_json


def benchmark(model_dir: Path, queries: list[str], warmup: int = 10, repeats: int = 200) -> dict:
    if not queries or repeats < 1 or warmup < 0:
        raise ValueError("Provide queries, positive repeats and non-negative warmup")
    process = psutil.Process()
    before = process.memory_info().rss
    start_load = perf_counter()
    classifier = IntentClassifier(model_dir)
    loaded = perf_counter()
    after = process.memory_info().rss
    fields = ("embedding_latency_ms", "classifier_latency_ms", "total_latency_ms")

    def measure(i):
        start = perf_counter()
        result = classifier.predict(queries[i % len(queries)])
        return result.embedding_latency_ms, result.classifier_latency_ms, (perf_counter() - start) * 1000

    first = measure(0)
    for i in range(warmup):
        measure(i)
    samples = np.array([measure(i) for i in range(repeats)])
    warm = {}
    for name, col in zip(fields, samples.T):
        warm[name] = dict(mean=float(col.mean()), **{f"p{p}": float(np.percentile(col, p)) for p in (50, 95, 99)})
    start = perf_counter()
    classifier.encoder.encode(queries, batch_size=32)
    throughput = len(queries) / (perf_counter() - start)
    cpu = platform.processor() or platform.machine()
    if Path("/proc/cpuinfo").exists():
        cpu = next(
            (
                s.split(":", 1)[1].strip()
                for s in Path("/proc/cpuinfo").read_text().splitlines()
                if s.startswith("model name")
            ),
            cpu,
        )
    return dict(
        cpu=cpu,
        threads=torch.get_num_threads(),
        rss_before=before,
        rss_after=after,
        rss_delta=after - before,
        model_version=classifier.version,
        mlp_bytes=(model_dir / "model.safetensors").stat().st_size,
        mlp_load_ms=classifier.head_load_ms,
        embedding_load_ms=classifier.encoder.load_seconds * 1000,
        load_ms=(loaded - start_load) * 1000,
        first_request=dict(zip(fields, first)),
        warmup=warmup,
        repeats=repeats,
        warm=warm,
        batch_size=32,
        batch_rows=len(queries),
        batch_rows_per_second=throughput,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True, help="Validation JSONL")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--repeats", type=int, default=200)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output file")
    queries = [r["text"] for r in read_rows(args.input)]
    random.Random(42).shuffle(queries)
    stats = benchmark(args.model_dir, queries[: max(256, args.repeats)], args.warmup, args.repeats)
    write_json(args.output, stats)
    logging.basicConfig(level=logging.INFO)
    logging.info("%s", stats)
