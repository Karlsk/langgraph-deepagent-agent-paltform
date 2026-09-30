# Task 5 — workflow chat SSE parity and outer checkpoint outcome

Status: DONE_WITH_CONCERNS (early excluded fixture incident; final gates pass). Base HEAD: 7b0481dc32e80d7c400f39e507c0b0a64534f87c. No worktree, subagents, push, merge, deployment, migrations, or unrelated container changes.

## Implementation

- `/chat/stream` now awaits `start_chat_stream` before constructing the response. `/chat/stream_async` calls the same startup. Strict task metadata/task_init is confirmed before the single detached producer starts. Live iteration only delivers frames and heartbeat comments; disconnect never cancels the graph. Strong task references remain.
- Runtime captures workflow ID/version/streaming capability from the selected published definition; later ORM App mutation cannot upgrade the existing closure. Snapshot reads use worker adaptation. The wrapper's frozen public signature and engine signatures are unchanged.
- Private `_ChatStreamTurn` ContextVar conveys a preallocated actual root run_id, scoped sink and returned RunResult across the worker boundary. It never enters graph config or checkpoint state. Only the selected pinned synchronous invocation binds Task 1's sink; both scopes reset. Shared registry/node state remains unchanged.
- Existing RunEventBridge projects process events and sanitizes node details. The host suppresses enhanced wrapper messages and emits one exact `RunResult.output.answer` only after runtime astream exhausts, including awaited checkpoint/state processing. Engine policy remains responsible for real delta eligibility and retry resets.
- Outer awaited failures emit reset, sanitized error and failed done, preserving known inner business status (including failure of final/error publication). Inner success audit is not rewritten. Tracing uses an independently opened DB session in a worker and keeps its established best-effort semantics. Fire-and-forget L2/memory semantics stay unchanged.
- Strict session-authorized replay/status distinguishes 404 absence/foreign tasks, 503 unavailable storage, and 422 negative cursor. Existing status/counter fields remain; completeness and run identity are added to status as well as updates.

## TDD evidence and development incident

`task-5-red.log`: corrected offline fixture against original HEAD, 4 expected failures: no node process frames; missing run_finished on inner-success/outer-failure; missing eager startup; unknown process chunk incorrectly became message. `task-5-green.log`: 4 passed after implementation.

`task-5-cache-red.log`: configured shared-cache fallback accepted process-local memory (DID NOT RAISE). Startup now rejects this configuration as unavailable; strict initialization exceptions are uniformly mapped to 503.

The **first development fixture was invalid**: injected fake model factory was bypassed because provider_ref was missing. After an initial missing-env failure, a temporary placeholder key permitted the fallback ChatOpenAI path to attempt network invocation and fail with Connection error. This is a real network attempt and those runs are excluded from offline acceptance. It is not acceptable to describe all development runs as zero network. `task-5-fixture-incident.txt` records the captured terminal excerpt and exact source-path diagnosis; the original redirected failure file was overwritten during correction, so that artifact is explicitly an excerpt rather than a complete original raw log. Final tests use explicit provider_ref and constructor guards that reject ChatOpenAI/ChatAnthropic fallback before I/O. No provider credentials are recorded.

## Compatibility changes and basis

- Legacy message/tool_call/summary/interrupt payloads and counters still behave the same. New seq/task_id identity fields are required by CONTRACT-v2 §4.16 / Spec §2.2. Old exact-dict service assertions now ignore only the new identity fields; dedicated new tests verify actual sequential identity and replay parity.
- Raw exception text in legacy error frames is replaced with a generic error, required by Spec §2.2 and the task's no-raw-exceptions constraint. No unsafe old string is retained to satisfy an outdated assertion.
- Initialization errors now raise before response creation, required by CONTRACT-v2 §4.16 / Spec §2.3. Old generator tests expecting post-200 error+done were updated to assert preflight exceptions. Route tests assert 503 from both startup paths.
- Detached trace persistence now always opens its own DB session. Existing service test fixture wires that session to its same isolated SQLite engine. This changes no trace schema or outcome.
- Two older runtime tests returned an AgentApp object as a fake workflow snapshot; actual loader returns WorkflowDefinition. The full suite exposed this incomplete substitute when streaming capability became a consumer. Fixtures now return complete WorkflowDefinition objects and assert immutable pin/capability across same-hash republishing.

## Verification

Commands use APP_ENV=test, LANGFUSE_TRACING_ENABLED=false, UV_NO_SYNC=1, UV_OFFLINE=1, private UV cache and the existing offline tiktoken cache. Heavy suites ran sequentially.

- First full unit: 3145 passed, 2 incomplete-snapshot-fixture failures, 409 deselected (`task-5-unit-initial.log`). Both named failures are fixed as described above.
- Initial guarded PostgreSQL product acceptance: 1 passed (`task-5-postgres.log`). Sandbox initially blocked local TCP; approved escalation ran only the guarded local endpoint. URL host/port/database/user and live database/user/server-port are checked before writes. Test uses a unique workflow and checkpoint thread, actual published store snapshot/host bridge/registry/DbRunRecorder/AsyncPostgresSaver, disconnects before any response iteration, reads the checkpoint through a fresh saver connection, asserts exactly one AI reply and one success run, then cleans only unique owned rows/thread.
- Coverage invocation using dotted module sources encountered an instrumentation/import collection error (`KeyError: pydantic.root_model` in third-party imports); switching coverage sources to filesystem directories avoids that import-time interference. This is not a product failure.

Final gate results, coverage and commit are appended below.

## Self-review

Changed files are the five approved production files plus new host/PG tests and narrowly updated existing service/API/runtime tests. No engine event policy or bridge implementation changes. Parent performs independent review. New-code safety assertions cover immutable pin, per-request overlapping roots/reset, cache initialization failure, midstream replay loss, exact Answer, postprocessing final-only/tools display, inner business failure, outer awaited state/checkpointer failure, final/error double failure, and eager detached execution. Existing deepagents service and runtime tests cover legacy message/tool/summary/interrupt/tracing compatibility.

## Final focused/PG results and warning resolution

- Final focused suite: **127 passed in 22.29s**, no warnings, with `-W error::ResourceWarning`, filesystem coverage sources `--cov=app/services/agents --cov=app/api/v1`, and JSON report (`task-5-focused.log`, `task-5-coverage.json`).
- Added executable line coverage, based on final `git diff --unified=0` and coverage JSON: chat_service 107/120 (89.2%), chatflow_graph 18/18 (100%), runtime 8/9 (88.9%), chat API 24/26 (92.3%), combined **157/173 (90.8%)** (`task-5-diff-coverage.txt`). These are changed executable lines, not a misleading whole legacy-module percentage.
- Final guarded PostgreSQL rerun after fixture updates: **1 passed in 0.33s**, no warnings (`task-5-postgres.log`).
- A previous focused coverage run showed 38 SQLite ResourceWarnings. They are **not claimed to be proven baseline warnings**. Retained evidence: `task-5-focused-resource-warnings.log`; GC reported unclosed sqlite3.Connection objects from SQLAlchemy compiler.py:7686/type_api.py:969 and pydantic model construction, including nonstream service tests and runtime workspace tests. Inspection found the affected owned service/API/runtime SQLite fixtures closed their Session but did not dispose their engine/pool. Added explicit engine.dispose at teardown in those fixtures. Final focused run with ResourceWarning promoted to error is clean, covering detached trace writes and these lifecycle fixtures. No warning is suppressed.
- Before fixture teardown cleanup, a full unit run had 3151 passed/409 deselected, but final full gates are rerun below to cover the exact fixture snapshot.

## Final gates and commit

- Final exact-snapshot full unit: `uv run pytest -m unit -q` → **3151 passed, 409 deselected in 75.69s**, no warnings (`task-5-unit.log`).
- Final `make check` executes `make lint` equivalent `uv run ruff check .` and `make typecheck` equivalent `uv run pyright`: **all checks passed; 0 errors, 0 warnings, 0 informations** (`task-5-check.log`).
- `git diff --cached --check` passed. Staged diff was inspected: exactly eleven Task5-owned source/test files. No ledger, report, coverage artifacts or unrelated files staged.
- Commit: **156b74b — feat(agents): expose workflow chat process and answer**.
- Implementation status: **DONE_WITH_CONCERNS**, solely to surface the excluded early network-attempt fixture incident and incomplete preservation of that original raw failure log. No known remaining product/test gate failure. Independent review remains controller-owned; this report does not close P6-01B or Task8 acceptance.

Files committed:

- app/services/agents/chatflow_graph.py
- app/services/agents/chat_service.py
- app/services/agents/runtime.py
- app/api/v1/chat.py
- app/schemas/chat.py
- tests/unit/agents/test_chat_workflow_sse.py
- tests/integration/agents/test_chat_workflow_sse_checkpoint.py
- tests/unit/agents/test_runtime.py
- tests/unit/agents/test_workflow_runtime.py
- tests/unit/api/test_chat.py
- tests/unit/services/test_chat_service.py
