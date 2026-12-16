# Memory implementation record (PR-0 through PR-6)

The following opening section records the historical PR-0/PR-1 scope. Current
Chat integration and durable writes are documented in the PR-5/PR-6 section below.

Scope: configuration, additive schema, scoped topic metadata, incremental writes,
and deterministic backfill. Chat still calls the original recent/vector adapters.
No semantic classification, retrieval planner, model reranker or paid model calls.

Implementation sequence (test first):
- [x] PR-0 configuration tests fail for missing package; implement pure frozen config.
- [x] Verify PR-0 and existing memory/RAG/provider regressions before schema work.
- [x] Schema/default/validation tests, additive migration after verified graph leaf.
- [x] Topic hierarchy and link permission tests, atomic idempotent adapters.
- [x] Incremental explicit-topic writes using the existing embedding path.
- [x] Batched no-LLM backfill, dry-run, resume, disabled-user skips and recovery tests.
- [x] Historical migration preservation, independent review and final regressions.

Design choices:
- UserMemory primary key, raw, vectors and existing save/retrieve behavior stay intact.
- Unknown metadata remains null/unclassified; status defaults active, index_version 0
  means pending. Hash is SHA256(raw UTF-8), nonunique (no destructive deduplication).
- Topics normalize Unicode NFKC + whitespace collapse + casefold; names cannot include
  slash. Paths have 1..3 segments and are unique per user and non-null scope_key.
- Default scope is user-default; custom scope is agent:<pk>. A default reader sees
  that user's scopes, a custom reader only its own. Links must EXACTLY match stored
  memory/topic scope, including when a default reader is permitted to see both.
- Hierarchies are immutable after creation; rename/move operations are deferred. This
  avoids descendant-path rewrites and concurrent cycle formation. Model save/clean
  and adapters validate parents and ownership; raw SQL/bulk updates are not APIs.
- No outbox/queues or classifier. Metadata writes use synchronous transactions with
  async bridges where needed. New writes with explicit topics are opt-in and atomic.
- Backfill only computes missing hashes and acknowledges existing topic links. It
  never guesses types/topics/times and respects existing server/user memory settings.

## PR-0 flags

`load_memory_config()` reads a fresh frozen `MemoryConfig` on each call. It imports
neither Django nor providers; it does no database/API work. Optional `environ`
accepts a mapping for independent tests. Enums accept surrounding whitespace and
case differences. Booleans accept true/false, 1/0, yes/no, on/off; invalid values,
including empty strings, raise an error naming the environment variable.

| Variable | Default | Accepted |
| --- | --- | --- |
| KHOJ_MEMORY_PIPELINE | legacy | legacy, topic |
| KHOJ_MEMORY_RETRIEVAL_MODE | vector | vector, bm25, hybrid |
| KHOJ_MEMORY_RERANKER | rules | rules, model |
| KHOJ_MEMORY_INDEX_STRICT | false | strict boolean |
| KHOJ_MEMORY_OBSERVABILITY | true | strict boolean |

These flags are configuration foundations, not chat-routing switches in this PR.
Even setting pipeline=topic does not activate a new chat retriever. A future
service dispatcher must call `config.require_available_pipeline()`; it currently
raises NotImplementedError for topic. Memory retrieval mode does not read or
modify KHOJ_RETRIEVAL_MODE. Reranking, strict degradation and observability are
reserved configuration only; no reranker or monitoring infrastructure is added.

## Schema and ownership

`UserMemory.MemoryType` has core_profile, constraint, active_task, episodic and
unclassified. L5 working context is not a persistent type.
`UserMemory.Status` has active, superseded and retracted. Legacy retrieval does not
filter on these new fields or expires_at; a regression test freezes that behavior.

| Added field | Stored type/default |
| --- | --- |
| memory_type | varchar(20), unclassified |
| status | varchar(16), active |
| importance, confidence | nullable float, normalized 0..1 |
| valid_from, valid_to, expires_at | nullable datetime |
| source_conversation | nullable FK to existing UUID Conversation, SET_NULL |
| source_turn_id | nullable varchar(200), opaque caller-supplied turn identifier |
| supersedes | nullable self FK, SET_NULL |
| content_hash | nullable indexed varchar(64), SHA256 of exact UTF-8 raw |
| index_version | nonnegative integer, 0 pending, 1 explicit/existing links indexed |

No uniqueness on content_hash: historical duplicates are retained. Unknown
importance/confidence/timestamps/sources remain NULL. `clean()` validates supplied
source/supersedes user and exact agent scope. It does not classify or resolve
conflicts. Float ranges and valid_from <= valid_to also have database checks.
Metadata edits should use model validation; the legacy save method is unchanged.

`database_memorytopic` contains BigAutoField id, user CASCADE FK, nullable agent
CASCADE FK, non-null scope_key, nullable self parent CASCADE FK, name,
normalized_name, canonical_path, aliases JSON list, nullable description,
active/archived status, and the inherited created_at/updated_at fields.
Database uniqueness is `(user, scope_key, canonical_path)`, independent of NULL
agent uniqueness. Empty scope/path is rejected by DB checks; a user/scope/parent
index supports child listing. Deleting a parent removes its subtree and links,
never UserMemory rows.

`database_memorytopiclink` contains BigAutoField id, memory CASCADE FK, topic
CASCADE FK, explicit/backfill tag_source, and inherited timestamps. Unique
`(memory, topic)` prevents duplicate edges. Deleting memory removes its links;
deleting topic preserves the original facts.

Scopes use actual persisted Agent identities. None and the current legacy default
Agent normalize to user-default; other agents use agent:<pk>. Public/protected
agents retain the access semantics of AgentAdapters.is_agent_accessible; private
agents require ownership. An unsaved Agent is rejected, not treated as None.
Default reads can see this user's custom-agent topics. A link still requires the
same user AND exactly matching memory/topic scope, even for a default reader.
Foreign/stale model objects do not grant authority: adapters and link validation
reload persisted ownership. Hierarchy names/parents/ownership are immutable;
aliases, description and status can be edited. Normalization uses Unicode NFKC,
whitespace collapse and casefold; slash/control characters and empty levels are
rejected, with 1..3 levels total.

Use model save/full_clean and these adapters for topic changes. Cross-row owner
and hierarchy validation cannot be expressed by ordinary SQL check constraints;
raw SQL, bulk_create and QuerySet.update must not be used to bypass these APIs.
No database triggers are introduced. Automatic rename/move and semantic topic
classification are deferred. Deleting the last topic link does not perform a
background classification or repair; callers must treat a missing link as pending.

## Topic adapter integration for future PRs

Import `MemoryTopicAdapters` from `khoj.database.adapters.memory`:

```python
from khoj.database.adapters.memory import MemoryTopicAdapters

leaf = MemoryTopicAdapters.ensure_topic_path(user, 'Khoj/RAG/BM25', agent)
links = MemoryTopicAdapters.link_memory_topics(user, memory_id, [leaf.pk], agent)
topics = MemoryTopicAdapters.get_memory_topics(user, memory_id, agent)
visible = MemoryTopicAdapters.list_topics(user, agent)
children = MemoryTopicAdapters.get_topic_children(user, leaf.parent_id, agent)

memory = await MemoryTopicAdapters.save_memory_with_topics(
    user, 'Caller supplied memory text', agent=agent,
    topic_paths=['Khoj/RAG/BM25', 'Khoj/RAG/RRF'],
)
```

Read/path/link methods are synchronous. Async future services can use
`await sync_to_async(method, thread_sensitive=True)(...)`. The opt-in save method
already bridges a synchronous transaction, checks the existing server/user memory
enabled rules before invoking the original embedding path, saves memory, creates
paths and links atomically. A failure rolls back database state; model inference
itself cannot be rolled back. It calls the original embedding generator once, adds
no semantic extraction/classification calls and no new provider. Tests mock this
existing embedding boundary and require no API keys.

With no topic_paths, the opt-in method leaves index_version=0 and type unclassified.
Original `UserMemoryAdapters.save_memory(user, memory, agent)` remains fully valid
and unchanged, including its existing enabled-setting behavior and embedding call.
Topic-aware linking computes the deterministic content hash and marks version 1;
it does not change raw, vectors, status, type or memory timestamps. Repeating path,
link or backfill operations is idempotent. Saving a new memory is still a new fact
record, like the legacy method; this PR does not implement semantic deduplication.
Path creation locks the user in a transaction; linking locks the memory and relies
on DB unique constraints. No signals, outbox, event queue or background classifier.

## Migration and backfill commands

Migration graph was inspected before generation: the single prior leaf was
`0100_add_deepseek_chat_model_type`. New migration is
`0101_memory_topic_metadata`, depending on that leaf. It only adds fields, tables,
checks and indexes; it does not regenerate embeddings, rebuild UserMemory,
classify old records or require pg_search. The migration test rolls back/forwards
only in the isolated Django test DB and compares old fields including timestamps
and the exact PostgreSQL vector text. Reversing this migration preserves old
UserMemory fields but removes the new topic/metadata tables and columns.

Example commands from the repository root, targeting an explicitly prepared
experimental/test database (adjust host/port to your environment):

```bash
POSTGRES_DB=test_memory_pr01 POSTGRES_PORT=15432 USE_EMBEDDED_DB=false \
  uv run --offline --no-sync python src/khoj/manage.py migrate database

POSTGRES_DB=test_memory_pr01 POSTGRES_PORT=15432 USE_EMBEDDED_DB=false \
  uv run --offline --no-sync python src/khoj/manage.py backfill_memory_metadata \
  --dry-run --batch-size 100 --limit 1000

POSTGRES_DB=test_memory_pr01 POSTGRES_PORT=15432 USE_EMBEDDED_DB=false \
  uv run --offline --no-sync python src/khoj/manage.py backfill_memory_metadata \
  --apply --batch-size 100 --limit 1000
```

Without --apply the command is read-only. --apply and --dry-run are mutually
exclusive. --user-id scopes the operation; --resume-after-id uses the existing
integer memory PK. --limit bounds rows scanned, including skipped/failed rows.
JSON reports total, unclassified, without_topics, estimated, batches, scanned,
updated/would_update, pending_topics, skip reasons, failed_ids and last_id.
One failed record does not roll back other rows; logs contain only PK and error
class. On errors, rerun without a resume cursor (or resume before the failed IDs);
last_id denotes last SCANNED, not last successful row. Check the errors field even
when the command completes. No models or embeddings are invoked by backfill.

Only missing content hashes are filled. Existing valid links can advance a pending
index_version to 1. Untagged records remain unclassified and pending; sources,
factual dates, importance, confidence, status and original timestamps are untouched.
Disabled server/user memory settings cause a skip in both dry-run and apply.
No new topics are inferred. New explicit tags should use the topic adapter.

## Verification and suggested commit split

Use the existing venv and a disposable PostgreSQL test database, with pgvector:

```bash
POSTGRES_DB=memory_pr01 POSTGRES_PORT=15432 PGCONNECT_TIMEOUT=5 USE_EMBEDDED_DB=false \
  uv run --offline --no-sync pytest -q \
  tests/test_memory_feature_flags.py tests/test_memory_schema.py \
  tests/test_memory_topic_index.py tests/test_memory_backfill.py
```

Django creates/reuses test_memory_pr01; the business database is not migrated.
In this environment uv cache is read-only under the sandbox; a writable cache can
be selected with UV_CACHE_DIR=/tmp/khoj-memory-uv-cache. Independent config import
is also tested in a child process which rejects Django/database/provider imports.
The migration check reports only the existing missing interface/compiled static
files directory warning; makemigrations --check finds no pending changes.

Suggested PR-0 commit: processor/memory/__init__.py, config.py, contracts.py and
feature flag tests. Suggested PR-1 commit: normalization.py, schema/model changes,
0101 migration, topic adapter, backfill, schema/topic/backfill tests and this
README. No commits, pushes or GitHub PRs are created by this task.

Future PR-2/PR-3 should consume MemoryConfig, UserMemory.MemoryType, MemoryTopic,
MemoryTopicLink and these adapters; they must implement actual query analysis and
retrieval before enabling Topic dispatch. Auto semantic topics, MemoryRetriever,
Topic chat integration, reranking, coverage checks, L5 context, conflict resolution
and the memories PUT delete/recreate issue remain outside these two PRs.


### Actual validation on 2026-10-31

Final isolated-db run: **293 passed, 0 failed, 0 skipped**, with four existing
FastAPI/Pydantic dependency deprecation warnings. Per-file counts:

| Test file | Passed |
| --- | ---: |
| test_memory_feature_flags.py | 24 |
| test_memory_schema.py | 9 |
| test_memory_topic_index.py | 19 |
| test_memory_backfill.py | 10 |
| test_memory_settings.py | 23 |
| test_rank_fusion.py | 19 |
| test_hybrid_retrieval.py | 11 |
| test_hybrid_search.py | 7 |
| test_deepseek_provider.py | 51 |
| test_deepseek_structured_output.py | 103 |
| test_hybrid_chat.py | 12 |
| test_retrieval_modes_api.py | 5 |

Exact runner: `.venv/bin/python /tmp/khoj-memory-pr01/run_tests.py` followed by all
12 files above and `--maxfail=1 --tb=short --junitxml=/tmp/khoj-memory-pr01/final.xml`.
The runner executes `uv run pytest -q` with POSTGRES_DB=memory_pr01,
POSTGRES_PORT=15432, USE_EMBEDDED_DB=false, PGCONNECT_TIMEOUT=5, UV_NO_SYNC=1 and
UV_OFFLINE=1, using the existing venv and writable temporary uv cache.
Reports: `/tmp/khoj-memory-pr01/final.log` and `final.xml`.

The previous independent memory eval tests also passed: 26 passed, using
`.venv/bin/pytest -q tests/evals/memory/test_eval_adapters.py`.
Full repository run with `--maxfail=1 --tb=short` stopped at the known existing
`tests/test_bm25_retriever.py::test_returns_existing_contract` failure:
90 passed, 2 skipped, 1 failed. The failure is raw_query + original_query where
original_query is None in the untouched document BM25 adapter. This same failure
was independently reproduced before PR-0/PR-1. It was not fixed in this scope.
The full repository suite is not claimed green; report is in
`/tmp/khoj-memory-pr01/full.log`.

Migration consistency and makemigrations --check --dry-run passed on the isolated
DB. Django check and the standalone backfill CLI dry-run emitted the existing
staticfiles.W004 warning for absent `src/khoj/interface/compiled`. CLI smoke
completed successfully with zero rows and zero writes; nonempty batch processing,
rollback/recovery and double-apply were validated by database tests.
Independent read-only code review found no outstanding important issue. Extra
unsaved-Agent regression tests failed before the fix and now pass in the final
suite. No paid models were called; migrations and rollback tests targeted only
test_memory_pr01, never the running Khoj business database.

## PR-2: pre-retrieval analysis and topic routing

PR-2 is opt-in through direct module calls; it does not change `/api/chat`,
`/api/chat/ws`, document RAG, the memory schema, or the default `legacy` pipeline.
Neither component reads memory bodies or performs dense/BM25/RRF retrieval.

```python
from khoj.processor.memory.config import MemoryConfig
from khoj.processor.memory.query_analyzer import MemoryQueryAnalyzer
from khoj.processor.memory.topic_router import MemoryTopicRouter

config = MemoryConfig(analyzer_mode="rules")
plan = await MemoryQueryAnalyzer().analyze(
    query="总结 Khoj 的所有升级", chat_history=recent_messages,
    user=user, agent=agent, config=config, now=timezone_aware_now,
)
routing = await MemoryTopicRouter().route(plan=plan, user=user, agent=agent, config=config)
```

`MemoryQueryPlan` and `TopicRoutingResult` live in the existing pure contracts
module. Memory type literals match `UserMemory.MemoryType`, including legacy
`unclassified`, and never introduce a persisted working-memory/L5 type.
`token_budget` is only a hint for later PRs, not context assembly.

The analyzer normalizes Unicode and common technical spellings, recognizes
unquoted Latin technical names, quoted names and explicit paths, classifies a
finite set of task kinds, and suggests information categories and memory types.
It does not invent allergy values, project subtopics or task status. Yesterday
and last week resolve to timezone-aware half-open calendar intervals using the
provided `now` (otherwise server-local aware time). Vague recent/current/latest
expressions remain labels rather than invented date ranges.

`KHOJ_MEMORY_ANALYZER_MODE=rules|hybrid` defaults to hybrid for independent calls.
Rules handle greetings and explicit fact/topic requests without a model call.
The deterministic `llm_decision` explains when reference resolution with useful
context, compound tasks or complex unknown semantics justify enhancement. Missing
reference evidence stays unresolved. No classifier model is introduced.

The injectable `MemoryAnalysisLLM` protocol supports offline tests. Production
`KhojMemoryAnalysisLLM` reuses `AgentAdapters.aget_agent_chat_model`,
`ConversationAdapters.aget_default_chat_model`, then `routers.helpers.send_message_to_model`.
It uses the existing provider capability negotiation (including DeepSeek JSON
object vs reasoner text fallback), not a new client or the main intent router.
There is at most one enhancement invocation per analysis; existing provider
adapters retain their bounded transport retries. The synchronous provider runs
on a worker thread. The analyzer's timeout bounds waiting but cannot terminate
an already-running provider request; existing transport timeouts still apply.

Invalid/missing providers, exceptions, timeout, invalid JSON, unknown enum values,
identity/filter fields, oversized responses/lists/strings or null lists fall back
to `rules_fallback`. Logs contain source, timing and error class only. Existing
provider empty-response warnings now omit the last message to protect context.
Prompts explicitly treat user/assistant text as untrusted data. Model entities
and hints require literal input/context evidence; generated paths are rejected.
Only the Router can confirm actual topic IDs. Models cannot supply database scope.

All budgets live in `MemoryConfig` and support `dataclasses.replace` in tests:
6 recent messages, 4000 context characters, 4000 query characters, 8-second caller
timeout, 0/1 enhancement calls, 12 routed topics, maximum tree level 3, 8 name/alias
candidates, 3 parent additions. Only the most recent four history windows are
examined. Both Khoj `by/message` and `role/content` messages are supported; image,
file and tool fields are ignored, Base64-like payloads and fenced logs removed.

Routing normalizes exact paths first, then matches actual names and aliases.
Exact matches suppress duplicate components while retaining independent hints.
PostgreSQL filters literal word boundaries before candidate limits. Name/alias
collisions remain ambiguous; explicit project ancestry can disambiguate, never
creation time or primary key. Summaries expand actual descendants breadth-first;
other tasks may add bounded parents without expanding siblings. Results deduplicate
by ID with deterministic ordering. Limits, unresolved references, ambiguity and
no matches set `fallback_needed`; PR-2 never executes fallback retrieval.

Every metadata query reuses PR-1 `_scope` with trusted user/Agent objects. Foreign
users are excluded; non-default agents require accessibility and exact agent/scope;
default agents retain visibility across the current user's agent scopes. Each
parent/child expansion also requires matching stored agent/scope. Archived topics
are excluded. No global topic cache, body/TopicLink join, vector or BM25 query is used.
Name/alias predicates may scan authorized Topic metadata on large indexes; PR-2
bounds result materialization and tree work, not the PostgreSQL query planner.

`coverage_unknown=True` always: a topic match proves neither that its memories
answer the question nor that all legacy memories have TopicLinks. PR-3 must use
this signal to account for unindexed memories even when `fallback_needed=False`.
PR-3 should consume the plan's queries/types/slots and routed IDs with its own
trusted scope checks for its single formal retrieval. Coverage/reranking belong
to PR-4; production Chat activation belongs to PR-5.

Run offline provider and database regressions (PostgreSQL/pgvector configured):

```bash
uv run pytest -q tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py
uv run pytest -q tests/test_memory_feature_flags.py tests/test_memory_schema.py tests/test_memory_topic_index.py tests/test_memory_backfill.py tests/test_memory_settings.py
uv run pytest -q tests/test_rank_fusion.py tests/test_hybrid_retrieval.py tests/test_hybrid_search.py tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py
```

All new tests use Mock LLM or Mock HTTP transport; no real provider key or paid
request is needed. This PR does not validate live provider availability or a full
production Topic Index performance envelope.

## PR-4: pure post-retrieval processing

`reranker.MemoryReranker`, `coverage.CoverageChecker`, and
`context_builder.MemoryContextBuilder` consume PR-3's authorized result only.
They perform no queries, model calls, writes, or retry retrieval. Chat defaults to the legacy path. PR-5 now activates the topic path explicitly
with `KHOJ_MEMORY_PIPELINE=topic`; see the integration section below.
The `MemoryReranker` enum in `contracts` is the existing configuration selector;
the executable class lives in `reranker` and implements rules only.

```python
from datetime import datetime, timezone
from khoj.processor.memory.config import load_memory_config
from khoj.processor.memory.reranker import MemoryReranker
from khoj.processor.memory.coverage import CoverageChecker
from khoj.processor.memory.context_builder import MemoryContextBuilder

config = load_memory_config()
ranked = MemoryReranker(config).rerank(
    plan, retrieved, routing, now=datetime.now(timezone.utc),
    # Optional: trusted, already authorized TopicLink metadata from the caller.
    # No links are loaded by these components.
    topic_ids_by_memory=authorized_topic_ids_by_memory,
)
candidate_coverage = CoverageChecker().check(plan, ranked.memories)
context = MemoryContextBuilder(
    config,
    token_counter=chat_token_counter,
    tokenizer_name=actual_chat_tokenizer_name,
    token_count_is_estimate=False,  # only when this is the actual model tokenizer
).build(plan, ranked, prompt_token_budget=remaining_prompt_allowance)
# PR-5: inject context.rendered_text as lower-trust historical data.
# Reserve message framing and the rest of the prompt separately.
# Never reconstruct prompt content from UserMemory.raw.
```

The counter receives the complete JSON envelope, including IDs, types, ranks,
topics and conflict references. Reuse the chat encoder/counting utility from
`khoj.utils.helpers` where it matches the actual model. A tiktoken counter for
untrusted text should encode ordinary data with `disallowed_special=()` so
special-token-looking content cannot raise or become a control token. Do not
claim an encoder fallback (e.g. GPT-4o for DeepSeek) is the actual tokenizer.
No tokenizer is loaded or downloaded by PR-4. Without an injected counter,
UTF-8 byte length is used and `token_count_is_estimate=True`; it is conservative
for byte-based tokenizers but is not a proof of every model's token limit.

The effective budget is the minimum of `plan.token_budget`,
`KHOJ_MEMORY_CONTEXT_TOKEN_BUDGET` (2048 by default), and the optional remaining
prompt allowance. Zero plan/remaining budgets return empty text; negative or
non-integer budgets and invalid counter returns raise `ValueError`.
`KHOJ_MEMORY_CONTEXT_MAX_MEMORY_CHARS` (16000) and
`KHOJ_MEMORY_POSTPROCESS_MAX_CANDIDATES` (100) bound processing. Records above the
character cap or unable to fit are skipped whole. No text compression occurs.
Final `slot_evidence` is recalculated using only selected text snapshots.

All scoring weights and type-specific half-lives are `MemoryConfig` fields.
Positive finite fused scores are divided by their maximum (rank fallback if
none is usable), never mixed with raw vector distances or BM25 scores. The
base score is `1*retrieval + 2*content + 4*slot + .6*topic + .5*type +
.3*temporal + .1*importance + .1*confidence`. Importance/confidence/type/time
bonuses require content, slot or authorized-topic relevance. Active tasks and
episodes decay with 30/90-day half-lives; stable profiles do not decay. The
soft diversity penalty is `.4 * previous selections sharing an authorized
topic`. Parent links receive half topic credit. Exact normalized text dedupes
facts; explicit live supersedes relations retain both records and conflict
metadata. A fixed aware `now` gives reproducible time scores.

Coverage recognizes restricted Chinese/English assertion patterns for allergies,
diet, budget, progress, pending work, preferences and profile; generic
constraints use concrete allergy/diet/budget evidence. Types alone never cover
a slot. Questions, hypothetical/third-party assertions and explicit conflicts
are unknown. Project slots also require entity/topic relevance; unsupported
slots and exhaustive summary claims are unknown. Missing means no recognizable
evidence in this batch, not that history lacks it. Rules are intentionally
incomplete: paraphrases, complex negation, multi-person relationships, implicit
scope and semantic conflicts need later work. `project_changes`,
`completed_work`, `facts` and `comparison_criteria` do not assert completeness.

Selection favors new required-slot evidence, then relevant constraints and the
reranked order. Serialization quotes role markers, newlines, JSON and Markdown
inside JSON strings, and declares historical data untrusted. This cannot by
itself prevent model prompt injection: PR-5 must preserve the message trust
boundary. Logs contain counts and rerank latency, never memory/prompt text.


## PR-5 / PR-6: Chat integration and durable writes

Chat POST, streaming and WebSocket share `event_generator`. The read boundary
calls `service.retrieve_chat_memories`: disabled returns an empty list; legacy
preserves the original pull/search calls and ID deduplication; topic calls
`MemoryService` once. Topic database failures return explicit empty degradation
in permissive mode, and propagate in strict mode. No request retries legacy.

`prompt.MemoryPrompt` is an explicit list-compatible carrier with an empty list
and a `context` attribute. Research, Image, Code and Diagram forward that same
object. The shared ChatML builder recognizes it before the legacy loop, injects
only `context.rendered_text` once as user data, and checks the call's actual
encoder, Memory cap and remaining prompt allowance. If it cannot fit, it drops
the entire envelope; it never reads snapshot/ORM raw or truncates a fact clause.
Provider fallback tokenizers remain estimates where no exact tokenizer exists.
The provisional PR-0 legacy-only availability guard is not the topic dispatcher;
use the service entrypoint. Ordinary lists retain legacy behavior.

Writes are independent of the read pipeline selector. Completed Chat saves are
awaited before the end-of-response signal. `ConversationAdapters.save_conversation`
delegates to `write_events.persist_turn`, which locks the user/conversation and
commits the turn and `MemoryWriteEvent` together. A duplicate completed turn is
immutable and cannot retroactively create an event for a turn saved while
Memory was off. Empty/interrupted/tool-in-progress and scheduled automation
turns create no automatic events. The scheduler adds `/automated_task` even for historical unprefixed jobs;
scheduled requests retain an automation marker after that prefix is stripped. Disabling Memory never deletes old data.

Migration `0102_memory_write_events` adds only the outbox table. It stores trusted
user/agent scope, conversation/turn identity, event type, a digest of the saved
user/assistant pair, status, attempts, due time, lease/token, sanitized failure
code and locally validated proposals. The `(user, conversation, turn, event_type)`
unique constraint is the idempotency key. Agent deletion/access revocation or
source edits fail closed. Workers recheck current Memory settings before model
extraction, before each embedding, and inside the final effects transaction.

The existing APScheduler registers a 30-second recovery job with one local
instance; PostgreSQL `select_for_update(skip_locked=True)` and per-event tokens
also fence concurrent workers. Leases last 180 seconds. Processing that loses its
token cannot commit. Expired leases can be reclaimed; at most three attempts
are allowed, with 30/60-second retry delays. Invalid JSON/schema/source or
unsupported model configuration fails permanently; transient exceptions retry.
The final transaction includes fact/topic effects and event completion. No
broker or request-local background task is required for durability.

Recovery entrypoint (uses configured providers; not a dry run):

```bash
python src/khoj/manage.py process_memory_events --limit 10
```

Apply the normal Django migration before running the upgraded server. The
recovery command initializes the configured embedding runtime first. Historical
`manage_memories` extraction now queues verified persisted turns with stable
IDs instead of executing model-generated string create/delete lists; turns
without a trustworthy ID are skipped. Its manual deletion mode retains existing
explicit administrative semantics. The old string extraction helper is
deprecated and refuses direct execution; automatic updates use durable events.

`extraction.ExtractedMemoryFact`/`FactBatch` are strict and bounded: at most 20
facts, 1000 characters per fact/evidence, 3 topic paths of depth at most 3,
known memory types/hints, explicit user origin, aware ordered validity times and
no user/agent/target IDs. A fact must canonically equal its evidence, retain
negation, and match an isolated assertion span in the persisted user turn.
Quoted, hypothetical or mixed ambiguous source turns are conservatively
rejected. Optional validity requires an explicitly stated ISO timestamp and
validity language; a date alone cannot authorize an invented time. This is a
limited evidence policy rather than general semantic entailment.

Model selection uses existing Agent/user defaults and `send_message_to_model`;
OpenAI-compatible capability checks delegate to `get_structured_output_support`.
DeepSeek JSON Object output is locally validated. Models for which that policy
reports no structured support (including the configured Reasoner case) are
rejected without extraction calls. Calls have a 30-second caller timeout;
already running provider threads may finish later, but cannot write data.
No new provider client or dedicated semantic model is introduced.

`lifecycle` deduplicates exact raw/hash matches across the active exact scope;
normalized/limited Memory-to-记忆 near duplicates use up to 200 current candidates.
Default scope includes NULL and the persisted default Agent identity, never
other custom Agents. Locally recognized explicit budget/RAG corrections may
supersede one same-property, same-scope current fact. Source event ordering and
later manual edits prevent stale replays from overriding newer state. Common
allergy contradictions, unsupported corrections and retractions remain pending
in validated event proposals; automatic hard deletion is deliberately refused.
Semantic conflict/deduplication coverage is limited and pending-confirmation UI
is future work. Original facts and source/supersedes history remain available.

Manual PUT computes a compatible embedding before a short locked transaction,
checks optimistic revision and current Memory settings, then updates raw,
embedding/model, hash and index version on the original row. IDs, user/agent,
source/history and existing TopicLinks remain intact. PostgreSQL maintains its
existing BM25 index transactionally; no index rebuild is performed.

Legacy rollback preserves the original queries, which do not understand the
new status/validity metadata. Topic retrieval enforces those filters; reverting
to legacy does not provide equivalent conflict/validity handling. This is an
intentional consequence of keeping legacy query/output semantics unchanged.
