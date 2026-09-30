# Task 1 report — TC-P6-01B-01

Status: **DONE**
Commit: `e3cdf45 feat(workflow): emit scoped execution events`

## Delivered

- Added the frozen defaulted `NodeMeta.execution_id` and `RunEvent` tail fields without changing existing positional fields or registry signatures.
- Added a run-scoped `ContextVar` event sink with paired reset, best-effort delivery, and static `NodeDeps.event_sink` fallback for direct/CLI runs. A scoped sink takes precedence.
- Emitted `run_started`/`run_finished` and paired `node_started`/`node_finished` after their matching recorder calls. Ordinary nodes, parallel Send bodies, nested workflows, and logical loop activations use unique execution IDs. Loop drain closes unfinished activation events before the run finishes.
- Preserved run/root/parent identity and node metadata, used actual completion order, and sanitized outputs/errors with a 10,000-character limit before delivery.
- Stored `execution_id` in the existing `workflow_node_runs.meta` JSON field; no migration.

## TDD evidence

1. RED: `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py -q` initially stopped at the expected missing `app.workflow._events` import. With the minimal importable no-op scaffold, the same command reported **8 failed** from missing events/identities.
2. RED for secret text: `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py::test_finished_event_redacts_sensitive_output_text -q` reported **1 failed** because `Authorization: Bearer private-canary` was present in the delivered output. The sanitizer change made it pass.
3. GREEN focused: `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py -q` → **12 passed**. Related lifecycle suite → **49 passed**.
4. GREEN full unit: `uv run pytest -m unit -q` → **3058 passed, 405 deselected**. The final post-format focused run again passed 12 tests.
5. `make lint` → **All checks passed**; `make typecheck` → **0 errors, 0 warnings**. Commands used `APP_ENV=test`, disabled Langfuse tracing, offline uv cache, and the prescribed tiktoken cache where applicable. No real network or LLM calls were used.

## Self-review

- Compared `NodeMeta` and `RunEvent` field order to CONTRACT-v2 §4.12; unchanged public registry/recorder signatures.
- Checked event order against audit calls, including recorder exceptions, and verified sink failures leave the business result intact.
- Checked `ContextVar` reset and overlapping root isolation, nested parent linkage, fanout/loop pair identities, actual finish order, static sink fallback, failed statuses, and JSON persistence with real compiled graphs and in-memory SQLite.
- Checked no `app.workflow` module imports `app.core`, `app.api`, or `app.services`; `git diff --cached --check` passed and only Task 1 files were staged.

Known concerns: none within Task 1 scope.

## Review fix round 1 — 2026-09-29

Commit: `bd21c13 fix(workflow): mask event secrets before truncation`

The independent review found a P1 leak when a quoted credential extended past the 10,000-character truncation boundary. The event sanitizer had truncated before masking, so the missing closing quote caused only the first word to be masked. I changed the pure engine sanitizer to normalize containers and arbitrary values, mask the full string, then apply the same truncation limit as the host audit recorder. No engine-to-host import was added.

Covering files: `tests/unit/workflow/test_sse_run_events.py` (new real graph + in-memory DB comparison) and `tests/unit/workflow/test_db_run_recorder.py` (existing audit behavior).

- RED: `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py::test_long_quoted_secret_masks_before_truncation_and_matches_audit -q` → **1 failed**; the emitted `note` contained `private-canary`, while the audit row contained `password: ***`.
- GREEN: `uv run pytest -m unit tests/unit/workflow/test_sse_run_events.py tests/unit/workflow/test_db_run_recorder.py -q` → **24 passed**. The new case also verifies ordinary long nonsecret text retains the 10,000-character truncation marker and event/audit output equality.
- Full unit: `uv run pytest -m unit -q` → **3059 passed, 405 deselected**.
- `make lint` → **All checks passed**; `make typecheck` → **0 errors, 0 warnings**; `git diff --cached --check` passed. The tests used the prescribed offline test environment and no real network or LLM calls.

Self-review: only `app/workflow/_events.py` and the covering test file were staged; frozen interfaces, audit/event ordering, sink isolation, and engine dependency direction are unchanged. Known concerns: none for this finding.
