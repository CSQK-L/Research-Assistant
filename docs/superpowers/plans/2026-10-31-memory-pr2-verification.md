# PR-2 verification record (2026-10-31)

All commands ran in `/home/agent/projects/khoj`. No paid API was called.

The exact test runner prefix used was:

```bash
.venv/bin/python /tmp/khoj-memory-pr01/run_tests.py
```

The existing runner sets `POSTGRES_DB=memory_pr01`, `POSTGRES_PORT=15432`,
`POSTGRES_HOST=127.0.0.1`, `PGCONNECT_TIMEOUT=5`, `USE_EMBEDDED_DB=false`,
`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `UV_CACHE_DIR=/tmp/khoj-memory-uv-cache`,
`UV_NO_SYNC=1`, `UV_OFFLINE=1`, then executes `uv run pytest -q` with the supplied
arguments. Ordinary unit tests still use the project's real PostgreSQL fixture.
Sandbox network access initially blocked that database; the same command was
rerun with approved local database access. This was an environment failure,
not a passing run or an implementation defect.

## Actual command arguments and outcomes

Each row below is appended to the exact prefix above; log files live under
`/tmp/khoj-memory-pr2/`.

| Arguments | Result | Log |
|---|---|---|
| `tests/test_memory_query_analyzer.py` (first RED) | 1 collection error: module not yet implemented | analyzer-red.log |
| `tests/test_memory_query_analyzer.py` (first implementation, sandbox) | 25 fixture errors: database access blocked | analyzer-green.log, subsequently overwritten by authorized rerun |
| `tests/test_memory_query_analyzer.py` (authorized rerun) | 25 passed | analyzer-green.log |
| `tests/test_memory_topic_router.py` (first RED) | 1 collection error: module not yet implemented | router-red.log |
| `tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py` | 41 passed | combined.log |
| `tests/test_memory_feature_flags.py tests/test_memory_schema.py tests/test_memory_topic_index.py tests/test_memory_backfill.py tests/test_memory_settings.py tests/test_rank_fusion.py tests/test_hybrid_retrieval.py tests/test_hybrid_search.py tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py` | 276 passed | regression.log |
| `tests/test_memory_query_analyzer.py -k 'native_khoj or erase_explicit'` | 3 failed, reproducing native-history and model task-erasure bugs | native-red.log |
| `tests/test_memory_topic_router.py -k 'collision or independent or starve'` | 3 failed, reproducing all reviewer findings | router-review-red.log |
| `tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py` | 47 passed after fixes | review-green.log |
| `tests/test_memory_query_analyzer.py -k 'production'` | 2 passed, 1 failed: provider empty-response warning exposed context | production-red.log |
| Full final command below, before last context tests | 326 passed after provider warning fix | final.log, later overwritten |
| `tests/test_memory_query_analyzer.py -k 'uninformative or prioritizes'` | 2 failed, reproducing uninformative-history model call and user-evidence truncation | context-red.log |
| Full final command below, after all fixes/tests | **333 passed**, 4 warnings, 18.04 s | final.log |

Final command (actual command; stdout/stderr redirected as shown):

```bash
.venv/bin/python /tmp/khoj-memory-pr01/run_tests.py tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py tests/test_memory_feature_flags.py tests/test_memory_schema.py tests/test_memory_topic_index.py tests/test_memory_backfill.py tests/test_memory_settings.py tests/test_rank_fusion.py tests/test_hybrid_retrieval.py tests/test_hybrid_search.py tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py > /tmp/khoj-memory-pr2/final.log 2>&1
```

The 333 tests include 57 new Analyzer/Router cases and 276 existing regressions.
Warnings concern Starlette/httpx TestClient and existing Pydantic deprecations.
No failing tests remain in this selected regression run.

Static verification:

```bash
.venv/bin/ruff check src/khoj/processor/memory/{contracts,config,query_analyzer,topic_router}.py src/khoj/database/adapters/memory.py tests/test_memory_{query_analyzer,topic_router}.py
git diff --check
```

Both passed. Initial Ruff found one unused test variable; removed before final run.

## Review and verification limits

Independent read-only review reported three important routing defects. All have
failing reproduction tests followed by a passing database regression run. The
reviewer did not modify files or call real models. Native message compatibility,
context prioritization, and provider log privacy were additionally verified.

The SQL capture test confirms the router's synchronous ORM path does not query
UserMemory, Entry, embeddings, memory bodies or descriptions; asynchronous route
uses the same implementation on the Django ORM thread. Scope tests cover exact
path, name, alias, children, default agent, other agents and other users.

Not executed: entire repository suite, live DeepSeek/other providers, production
load tests, pg_search integration requiring its own disposable setup, and PR-3+
retrieval/chat activation (outside scope). Metadata name/alias matching can scan
large authorized indexes; returned rows and tree expansion are bounded. Caller
LLM timeout cannot cancel the existing synchronous provider worker or its bounded
transport retries. `coverage_unknown=True` is intentional and must be honored by
PR-3 for unlinked legacy memories.

The pre-existing `models/__init__.py` changes, PR-1 schema/migration/backfill and
existing evaluation artifacts were retained. No commit, push or PR was made.
