# Task 2 report — P5 task execution and API split

Status: DONE

## Implemented

- Added `/workflows/{id}/tasks` and routed deprecated `/execute` through the same private task service. Both accept a direct input object and reject chat with 409. Task success returns exactly `outputs`, `run_id`, `workflow_version`, and `duration_ms` in the host envelope.
- Added field-level 422 issues with no submitted values in messages and no started run. Malformed non-object bodies use the same envelope. `/execute` always sends `Deprecation: version="workflow.execute"` from the route and sends `Sunset` only for a configured fixed HTTP date.
- Added independent `workflows_tasks` rate limit and `WORKFLOW_EXECUTE_SUNSET_AT` setting.
- Validated the final projected output before `finish_run`; violations yield a failed result and failed run audit. Preserved the frozen `WorkflowRegistry.execute_workflow` and `RunResult` signatures.
- Added an optional private definition preflight callback to `_execute_current_workflow_details`. It runs under the same workflow ID selection lock, on the exact selected definition, before the run starts. The default path for existing callers is unchanged.
- Migrated only the old `/execute` response and input-wrapper assertions in `test_api.py`, as separately authorized. Logs remain covered through the persisted run detail endpoint.

## TDD evidence

RED command (offline environment noted below):

`uv run pytest -q tests/unit/workflow/test_api_tasks.py tests/unit/workflow/test_api_execute_split.py tests/unit/workflow/test_registry_recorder.py`

Initial result: 5 failed, 13 passed, 2 setup errors. The new `/tasks` route returned 404, the output mismatch returned success, and the old route had no deprecation/Sunset behavior. The two setup errors were new-test fixture wiring and were corrected before GREEN.

GREEN focused command:

`uv run pytest -q tests/unit/workflow/test_api_tasks.py tests/unit/workflow/test_api_execute_split.py tests/unit/workflow/test_registry_recorder.py`

Final result: 23 passed. A broader focused run covering the existing API and registry paths passed 220 tests before the final malformed-body regression was added.

Final project gates:

- `uv run pytest -q -m unit`: **2873 passed, 379 deselected** (54.74 s).
- `make lint`: **All checks passed**.
- `make typecheck`: **0 errors, 0 warnings**.
- `git diff --check`: passed.

All Python commands used `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache`. Tests used no real network or LLM.

## Files changed

- `app/workflow/registry.py`
- `app/workflow/api.py`
- `app/core/config.py`
- `app/services/agents/workflow_bridge.py` (explicitly authorized to close the selection/preflight race)
- `tests/unit/workflow/test_api_tasks.py`
- `tests/unit/workflow/test_api_execute_split.py`
- `tests/unit/workflow/test_registry_recorder.py`
- `tests/unit/workflow/test_api.py` (narrowly authorized legacy expectation migration)

## Self-review

Confirmed the response shape and exact deprecation header, no default Sunset, independent task rate key, no `input` envelope unwrapping, no run on 422, failed audit on output contract mismatch, and preflight/actual run version alignment. The preflight callback and execution selection share one lock and one chosen definition; a deterministic test verifies preflight version equals returned and persisted run version after a new committed version. No remaining concerns.

## Independent review fixes

The independent review identified two P2 request-boundary gaps. Explicit JSON `null` had been treated as an omitted body, and framework failures could bypass the deprecated route's headers. I added RED tests before changing implementation:

`uv run pytest -q tests/unit/workflow/test_api_tasks.py::test_explicit_null_does_not_start_empty_input_run tests/unit/workflow/test_api_execute_split.py::test_execute_auth_failure_keeps_deprecation_headers tests/unit/workflow/test_api_execute_split.py::test_execute_malformed_json_keeps_deprecation_header tests/unit/workflow/test_api_execute_split.py::test_execute_rate_limit_keeps_deprecation_header`

RED result: **5 failed**. Both explicit-null route cases started a task instead of returning 422; auth, malformed JSON, and throttled responses lacked `Deprecation`.

The request body is now inspected to distinguish omission from explicit `null`. An exact-path ASGI response wrapper adds `Deprecation` and optional configured `Sunset` to every response from `POST /workflows/{id}/execute`, including responses produced before endpoint invocation. It is installed in the host app and the real-router test harness. Other routes are not matched.

GREEN for the same five cases: **5 passed**. Final gates after these fixes: `uv run pytest -q -m unit` **2878 passed, 379 deselected**; `make lint` **passed**; `make typecheck` **0 errors, 0 warnings**; `git diff --check` **passed**. The same offline environment above was used. Files changed for the review fix: `app/workflow/api.py`, `app/main.py` (narrowly authorized), `tests/unit/workflow/test_api.py`, `tests/unit/workflow/test_api_tasks.py`, and `tests/unit/workflow/test_api_execute_split.py`. Self-review found no remaining concerns.
