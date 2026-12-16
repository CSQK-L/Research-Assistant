# Memory evaluation implementation plan

Goal: implement the supplied specification entirely inside this directory.
Architecture: immutable history/request types separate system inputs from evaluator
labels; pure loaders/scorers/comparison; lazy Django adapters for isolated ingestion
and the actual recent-plus-vector legacy path. Topic and end-to-end fail explicitly.
Stack: Python standard library, existing pytest, Django, embedding interface.

- [x] Write offline contract tests; observe failures before implementation.
- [x] Implement validated official LoCoMo and PersonaMem-v2 text/32K loading,
  deterministic group/category sampling, and history-only requests.
- [x] Implement explicitly named normalized token F1, evidence metrics, strict
  deterministic choice grading and paired comparison with scored denominators.
- [x] Implement idempotent ingestion into dedicated test database/users, preserve
  source mapping, and adapt actual legacy recent-plus-vector retrieval.
- [x] Implement CLI, manifests, JSONL results, dry-run and prediction-file grading.
- [x] Verify offline tests, CLI smoke tests, available regression tests and document
  concrete limitations and future adapter integration.

Review focus: malformed evidence, history-path traversal, labels in history metadata,
foreign memories/identity collisions, mismatched corpora/configs, unavailable variants,
missing predictions, top-k below scoring cutoff, and zero token budgets.

Decisions: user explicitly requested implementation in current checkout and restricted
all changes to this directory; no separate worktree or external plan files. Offline
pytest config must bypass the repository conftest which unconditionally opens a DB.
No answer-generation or extraction provider is introduced; end-to-end is a budgeted
reserved entry point with no calls. External predictions can be graded offline.

Verification: 26 offline tests; 207 selected regressions; isolated real-DB/local-model CLI smoke passed.
Full suite stopped at independently reproduced existing BM25 original_query=None failure (89 passed, 2 skipped).
Independent review found and verified correction of embedding-vector reuse: corpus identity now includes weights/config fingerprint.
