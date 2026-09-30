# Task 4 implementation report — TC-P6-01B-03

Status: COMPLETE, pending independent review. Commit: `fab0b3a` — `feat(workflow): stream task execution progress`. Branch: `workflow-reimp`. No worktree, push, merge, deployment, or subagents.

## Result and interfaces

- `PreparedWorkflowRun` holds a detached root definition, immutable selected `(workflow_id, version)` closure, and preflight-normalized input. `_prepare_current_workflow(session, registry, workflow_id, preflight)` reads under the existing same-ID lock. `_execute_prepared_workflow(prepared, registry, run_ctx)` binds the exact selected tree and executes once with no request DB session. Existing `_execute_current_workflow_details` reuses them; `/tasks` JSON shape remains unchanged.
- `POST /workflows/{workflow_id}/tasks/stream` applies the existing task preflight, checks deployment cache readiness, allocates run identity, awaits `RunEventBridge.create(StreamTaskInit(...))`, starts one detached worker, and returns SSE with proxy buffering disabled. The worker binds `use_run_event_sink` in its execution thread and publishes complete `task_result` or sanitized `error`, then one `done` via the bridge. It does not synthesize a terminal frame when the bridge intentionally closes delivery under uncertain finalization.
- `GET /workflows/{workflow_id}/tasks/updates` uses strict shared metadata/snapshot reads. Only task creator or configured workflow admin with the matching workflow ID may read. Negative cursor is 422; unknown/unauthorized is 404; unavailable buffer is 503. The exact data keys are `events,status,next_cursor,replay_state,replay_incomplete,run_id`.
- The two routes use independent `workflows_tasks_stream` and `workflows_tasks_updates` rate-limit settings. Deployed streaming requires an initialized Valkey cache; explicit memory remains limited to development/test. The backend Docker image now installs the existing locked `cache` extra in both sync steps; `docs/docker.md` describes the deployment requirement.

## RED → GREEN evidence

Commands used `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache` and the existing local `TIKTOKEN_CACHE_DIR`.

1. `uv run pytest -m unit tests/unit/workflow/test_api_task_stream.py -q` before implementation: **7 failed**, all because the missing stream/updates routes returned 404. Raw log: `task-4-red.log`.
2. After the first implementation: **7 passed** (`task-4-green-initial.log`). An explicit exact replay-data-shape assertion then failed because the generic host projector appended `metadata`; this was a valid second RED (`task-4-red-shape.log`). A dedicated success envelope fixed it.
3. Focused final: `uv run pytest -m unit tests/unit/workflow/test_api_task_stream.py -q` → **15 passed** (`task-4-focused-final.log`). Tests exercise prestream 401/403/404/409/422/503 and zero runs, deployment cache guard, separate limiter counters, creator/admin/wrong-workflow/unknown cursor read paths, full business output beyond audit truncation, failed run terminal semantics, and PUT after prepare.
4. Guarded local PostgreSQL integration: `uv run pytest -m integration tests/integration/workflow/test_p6_task_stream.py -q` → **3 passed** (`task-4-integration-escalated.log`). The real registry/recorder test confirms live frames = authorized replay = persisted audit identity. A competing PUT changes root and child after preparation; the run retains root v2 and child v1. A response whose generator disconnects before a live frame still finishes its one audit run and can be replayed.
5. `uv run pytest -m unit -q` → **3126 passed, 408 deselected** (`task-4-unit-all.log`). `make lint` → all checks passed (`task-4-lint.log`). `make typecheck` → 0 errors/warnings (`task-4-typecheck.log`). Focused added executable line coverage from `task-4-coverage.json` and `git diff --unified=0`: bridge 16/16 (100%), API 71/85 (83.5%), combined 87/101 (86.1%). `git diff --check` passed.

The first guarded PostgreSQL attempt could not connect because the filesystem/network sandbox denied local TCP (`Operation not permitted`); the same test passed with reviewed escalation against the previously authorized isolated `127.0.0.1:15449` database. Its raw traceback is retained privately at `/private/tmp/p6-task4-integration-sandbox-raw.log`; the workspace `task-4-integration.log` contains a credential-free summary. No other database/container was used or modified.

## Self-review and boundaries

- The selected root and descendants are deep-copied before the pump. The registry's run-scoped selected-versions context, not a later current-definition lookup, controls compilation and child resolution. A test forces the competing PUT between preparation and worker execution.
- The worker is created only after confirmed strict task initialization; all tested prestream failures create zero run rows. Disconnect only closes the bridge's client delivery; execution and replay continue. The route never calls lower-level terminal buffer functions or retries a run.
- Strict updates authorization uses owner ID and workflow metadata, not task/run ID as permission. It does not alter the existing P3 run audit authorization pipeline.
- No real external network, LLM, or live Valkey was used. Task 3's Valkey adapter and uncertain-write semantics are relied on through the accepted bridge; this task tested explicit memory and the production readiness guard. The Docker image was not built or deployed.
- The first failure test fixture attempted to persist an invalid DSL reference; it was corrected to a valid Python node that fails at runtime before final tests. That fixture setup error was not counted as contract RED.

## Files and handoff

Changed: `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/core/config.py`, `deploy/Dockerfile.backend`, `docs/docker.md`; added `tests/unit/workflow/test_api_task_stream.py`, `tests/integration/workflow/test_p6_task_stream.py`.

Task 5 can follow the task route's `RunEventBridge.create → detached pump → bridge.publish/finish → bridge.events` pattern and use strict `get_stream_task_metadata`/`read_stream_task` for authorized updates. A run-scoped sink must be bound inside the synchronous worker. The bridge may intentionally EOF without `done` after an uncertain final write; callers must not invent a terminal frame or rerun the graph.

## Fix round 1 — known business status after host delivery failure

Independent review (`task-4-review.md`, Important I1) found that the pump's catch path discarded a known root `RunResult.status` if a later `bridge.publish` failed. The route now records the result status immediately after the worker returns and includes it in fallback `done.workflow_status`; exceptions before a result still omit that field. This changes only the private pump and its focused regression test. It leaves the accepted bridge's uncertain final-ack closure, idempotent finish, and one-run policy intact.

Fix commit: `7b0481d` — `fix(workflow): retain business status on task delivery failure`.

RED: `uv run pytest -m unit tests/unit/workflow/test_api_task_stream.py -q` → **2 failed, 16 passed** (`task-4-fix1-red.log`). The two failures were post-result publication failures for successful and failed business results; the pre-result exception case already passed. An earlier test-double setup run failed all three because it also made the pre-result error frame fail; that setup was corrected before counting behavioral RED.

GREEN and gates: focused unit **18 passed** (`task-4-fix1-green.log`); full unit **3129 passed, 408 deselected** (`task-4-fix1-unit-all.log`); `make lint` all checks passed (`task-4-fix1-lint.log`); `make typecheck` 0 errors and warnings (`task-4-fix1-typecheck.log`). All used the same offline test environment as above. No integration rerun was needed because only the post-result host-delivery catch changed. `git diff --check` passed; only `app/workflow/api.py` and `tests/unit/workflow/test_api_task_stream.py` changed for this correction.
