"""Local public-data memory evaluation. See README before enabling database writes."""

import argparse
import asyncio
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from .backends import LegacyMemoryBackend, TopicMemoryBackend
from .compare import load_run, summarize
from .datasets import case_fingerprint, digest, load_locomo, load_personamem, sample_cases
from .ingest import ingest_history, initialize_django
from .metrics import evidence_scores, score_answer


def file_sha256(path):
    checksum = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def unscored_row(case, variant, phase, status):
    return {
        "case_id": case.case_id,
        "dataset": case.dataset,
        "variant": variant,
        "phase": phase,
        "query": case.query,
        "category": case.category,
        "reference_answer": case.reference_answer,
        "evidence_ids": list(case.evidence_ids),
        "evidence_mappable": case.evidence_mappable,
        "options": list(case.options),
        "retrieved_memory_ids": [],
        "retrieved_source_ids": [],
        "actual_retrieval_mode": None,
        "retrieval_ms": None,
        "memory_tokens": None,
        "candidate_count": None,
        "model_calls": None,
        "prediction": None,
        "evidence_recall_at_5": None,
        "evidence_recall_at_10": None,
        "all_evidence_at_5": None,
        "all_evidence_at_10": None,
        "answer_score": None,
        "answer_metric": None,
        "unparseable_answer": False,
        "status": status,
        "error_type": None,
    }


async def evaluate(case, backend, *, top_k, max_memory_tokens, variant="legacy", token_counter=None):
    if top_k <= 0 or max_memory_tokens < 0:
        raise ValueError("top-k must be positive and memory token budget nonnegative")
    start = perf_counter()
    result = await backend.retrieve(case.request(), top_k=top_k)
    elapsed = (perf_counter() - start) * 1000
    hits = result.hits[:top_k]
    injected = []
    # Library clients can provide their fixed answer tokenizer. CLI supplies the
    # local embedding tokenizer. Without one, use a conservative UTF-8 byte bound
    # and label it as a bound rather than pretending to count model tokens.
    counter = token_counter or (lambda value: len(value.encode("utf-8")))
    for hit in hits:
        proposed = "\n".join([*(h.text for h in injected), hit.text])
        if counter(proposed) > max_memory_tokens:
            break
        injected.append(hit)
    context = "\n".join(h.text for h in injected)
    row = unscored_row(case, variant, "retrieval", "ok")
    row.update(
        {
            "retrieved_memory_ids": [h.memory_id for h in hits],
            "retrieved_source_ids": [h.source_id for h in hits],
            "actual_retrieval_mode": result.actual_mode,
            "retrieval_ms": elapsed,
            "memory_tokens": counter(context),
            "candidate_count": len(hits),
            "model_calls": result.model_calls,
            "injected_memory_ids": [h.memory_id for h in injected],
            "injected_source_ids": [h.source_id for h in injected],
            "injected_memories": context,
            "memory_token_method": "provided_tokenizer" if token_counter else "utf8_byte_upper_bound",
        }
    )
    reliable = case.evidence_mappable and all(h.source_id is not None for h in hits)
    for k in (5, 10):
        recall, all_evidence = evidence_scores(
            row["retrieved_source_ids"], case.evidence_ids, k, reliable and top_k >= k
        )
        row[f"evidence_recall_at_{k}"] = recall
        row[f"all_evidence_at_{k}"] = all_evidence
    return row


def predictions_from(path, case_ids):
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    predictions = {row["case_id"]: row["prediction"] for row in rows}
    if len(predictions) != len(rows) or set(predictions) != set(case_ids):
        raise ValueError("Predictions must contain exactly one entry for every sampled case ID")
    if any(not isinstance(value, str) for value in predictions.values()):
        raise ValueError("Predictions must be strings")
    return predictions


def write_results(output, config, cases, rows):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    artifacts = [output, output.with_suffix(".manifest.json"), output.with_suffix(".inputs.jsonl")]
    if len(set(artifacts)) != 3 or any(p.exists() for p in artifacts):
        raise ValueError("Output artifacts already exist or paths collide; select a new --output")
    manifest = {
        "schema_version": 1,
        "config": config,
        "case_ids": [c.case_id for c in cases],
        "case_fingerprints": {c.case_id: case_fingerprint(c) for c in cases},
        "summary": summarize(rows),
    }
    # inputs is the ONLY artifact appropriate for an answer provider. The result
    # and manifest are evaluator artifacts and may contain labels.
    inputs = [
        {
            "case_id": r["case_id"],
            "query": r["query"],
            "options": r["options"],
            "memories": r.get("injected_memories", ""),
        }
        for r in rows
    ]
    for path, content in zip(
        artifacts,
        [
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in inputs),
        ],
    ):
        with path.open("x", encoding="utf-8") as file:
            file.write(content)


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--dataset", required=True, choices=["locomo", "personamem-v2"])
    result.add_argument("--data-path", required=True)
    result.add_argument("--data-root", help="PersonaMem download root containing data/chat_history_32k")
    result.add_argument("--variant", choices=["legacy", "topic", "topic_no_index"], default="legacy")
    result.add_argument("--phase", choices=["retrieval", "score", "end-to-end"], default="retrieval")
    result.add_argument("--sample-size", type=int, help="Default: LoCoMo 80, PersonaMem-v2 40")
    result.add_argument("--conversation-count", type=int, default=4, help="LoCoMo group cap")
    result.add_argument("--seed", type=int, default=42)
    result.add_argument("--top-k", type=int, default=10)
    result.add_argument("--max-memory-tokens", type=int, default=2048)
    result.add_argument("--output", required=True)
    result.add_argument("--dry-run", action="store_true")
    result.add_argument("--eval-database", help="Explicit test_memory_eval_<name> database; must match Django settings")
    result.add_argument("--embedding-path", help="Pre-downloaded local SentenceTransformer model directory")
    result.add_argument("--predictions-path", help="Offline JSONL: case_id, prediction")
    result.add_argument("--retrieval-results", help="Required for score phase, original retrieval JSONL")
    result.add_argument("--answer-model", default="none", help="Identity of external prediction model/protocol")
    result.add_argument(
        "--max-model-calls", type=int, default=0, help="Reserved end-to-end budget; no LLM calls implemented"
    )
    return result


async def retrieve_cases(cases, store, args, counter):
    prepared, rows = {}, []
    for case in cases:
        request = case.request()
        key = digest({"user": request.user_id, "history": [asdict(t) for t in request.history]})
        if key not in prepared:
            prepared[key] = await ingest_history(request, store)
        user, mapping = prepared[key]
        backend = LegacyMemoryBackend(user, mapping)
        rows.append(
            await evaluate(
                case,
                backend,
                top_k=args.top_k,
                max_memory_tokens=args.max_memory_tokens,
                variant=args.variant,
                token_counter=counter,
            )
        )
    return rows


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    try:
        if args.top_k <= 0 or args.max_memory_tokens < 0 or args.max_model_calls < 0:
            raise ValueError("top-k must be positive; token and model-call budgets must be nonnegative")
        if args.variant != "legacy":
            TopicMemoryBackend(args.variant)
        if args.phase == "end-to-end":
            raise NotImplementedError("End-to-end extraction is not integrated; budget reserved, no model calls made")
        if args.predictions_path and (args.phase != "score" or args.answer_model == "none"):
            raise ValueError("Predictions require --phase score and an explicit --answer-model identity")
        if args.phase == "score" and (not args.predictions_path or not args.retrieval_results or args.dry_run):
            raise ValueError("score requires --predictions-path, --retrieval-results and no --dry-run")
        size = args.sample_size if args.sample_size is not None else (80 if args.dataset == "locomo" else 40)
        if args.dataset == "locomo":
            cases = sample_cases(load_locomo(args.data_path), size, args.seed, args.conversation_count)
        else:
            cases = load_personamem(args.data_path, args.data_root, size, args.seed)
        config = {
            "dataset": args.dataset,
            "dataset_sha256": file_sha256(args.data_path),
            "sample_sha256": digest([case_fingerprint(c) for c in cases]),
            "sample_size": size,
            "seed": args.seed,
            "top_k": args.top_k,
            "max_memory_tokens": args.max_memory_tokens,
            "variant": args.variant,
            "phase": args.phase,
            "dry_run": args.dry_run,
            "conversation_count": args.conversation_count if args.dataset == "locomo" else None,
            "answer_model": args.answer_model,
            "max_model_calls": args.max_model_calls,
            "protocol": "raw_turn_recent10_vector_v1",
            "answer_metric": "normalized_token_f1" if args.dataset == "locomo" else "mcq_accuracy",
            "choice_shuffle": "sha256_case_id_v1",
        }
        if args.dry_run:
            rows = [unscored_row(c, args.variant, args.phase, "dry_run") for c in cases]
        elif args.phase == "score":
            previous = load_run(args.retrieval_results)
            for key in ("dataset", "dataset_sha256", "sample_sha256", "seed", "top_k", "max_memory_tokens", "variant"):
                if previous["config"].get(key) != config[key]:
                    raise ValueError(f"Score input does not match retrieval experiment: {key}")
            if previous["config"]["phase"] != "retrieval" or any(r["status"] != "ok" for r in previous["cases"]):
                raise ValueError("Only actual successful retrieval results can be answer-scored")
            if [c.case_id for c in cases] != [r["case_id"] for r in previous["cases"]]:
                raise ValueError("Score case IDs differ from retrieval experiment")
            predictions = predictions_from(args.predictions_path, [c.case_id for c in cases])
            rows = []
            for case, row in zip(cases, previous["cases"]):
                row.update(score_answer(case, predictions[case.case_id]))
                row.update(phase="score", prediction=predictions[case.case_id])
                rows.append(row)
            config["embedding"] = previous["config"].get("embedding")
            config["tokenizer"] = previous["config"].get("tokenizer")
            config["predictions_sha256"] = file_sha256(args.predictions_path)
        else:
            store, embedding = initialize_django(args.eval_database, args.embedding_path)
            from khoj.utils import state

            tokenizer = state.embeddings_model[embedding["name"]].embeddings_model.tokenizer
            counter = lambda value: len(tokenizer.encode(value, add_special_tokens=False))
            config["embedding"] = embedding
            config["tokenizer"] = "local_embedding_tokenizer_v1"
            rows = asyncio.run(retrieve_cases(cases, store, args, counter))
        write_results(args.output, config, cases, rows)
        print(json.dumps({"output": args.output, "cases": len(rows), "summary": summarize(rows)}, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError, NotImplementedError) as exc:
        print(f"Memory evaluation refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
