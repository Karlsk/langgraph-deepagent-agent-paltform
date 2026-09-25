# Task 4 implementation report

Status: DONE; independent controller review pending.

Base: `e6c6a1a8e713aed3aed5bd347837c200da18fe40` on `workflow-reimp`.
Head: `17bee17245163deb6fa5f13d9ea9b163f615d974`.
Commit: `feat(workflow): audit each chatflow turn` (local only). Working tree clean after commit.

## Delivered behavior

- The chatflow wrapper receives the LangGraph `RunnableConfig`, takes its checkpoint `configurable.thread_id` as session ID and authenticated metadata as creator, and creates a new `RunContext` for each node invocation. The context has `trigger="chat"`, `mode="release"` and a fresh run ID. The existing private `execute_host_workflow(..., run_ctx=...)` bridge forwards it; the registry still owns selected-definition kind, trace, normalized actual input, and snapshot. No public graph/runtime/registry signature changed.
- The wrapper sends a fresh `{"messages": list(state["messages"])}` for each turn. Both `WorkflowAppRuntime._run` and `_stream` invoke the same wrapper node. A failed turn raises as before; its context cannot be reused by the following turn. Existing reply projection is unchanged.
- The already-reviewed Task 3 bridge opens its own definition read session and the recorder opens a separate session per operation. Task 4 did not duplicate that bridge or pass a request session into workers. No edit to `workflow_bridge.py` or `runtime.py` was needed.
- Controller's appended TC-P3-02 dependency fix: `_record_best_effort` now uses a safe callable-type name when a valid audit callback lacks `__name__` (for example, `functools.partial`). An audit outage still cannot change a successful business result or leak exception payloads.

## Files

Production: `app/services/agents/chatflow_graph.py`, `app/workflow/_audit.py`.
Tests: `tests/unit/agents/test_workflow_runtime.py`, `tests/unit/workflow/test_registry_recorder.py`, `tests/integration/workflow/test_p3_chat_audit.py`.

## RED/GREEN and verification

All commands sourced `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh` first. It sets test/offline cache flags and disables Langfuse tracing. Complete outputs are retained in the logs named below. The PostgreSQL fixture checked both the URL and live database/user identity before cleanup; the only target was `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`.

1. RED chat seam: `uv run pytest -m unit tests/unit/agents/test_workflow_runtime.py -q` -> `2 failed, 10 passed`, exit 1, `task-4-red.log`. Both new tests observed missing `RunContext` on the pre-change wrapper.
2. RED callback failure: `uv run pytest -m unit tests/unit/workflow/test_registry_recorder.py::test_partial_recorder_method_failure_remains_best_effort -q` -> `1 failed`, exit 1, `task-4-partial-red.log`. `partial` lacked `__name__`; the audit error handler changed the business result to failed.
3. GREEN focused: `uv run pytest -m unit tests/unit/agents/test_workflow_bridge.py tests/unit/agents/test_workflow_runtime.py tests/unit/workflow/test_registry_recorder.py -q` -> `37 passed`, exit 0, `task-4-green.log`.
4. Guarded real PostgreSQL: `uv run pytest -m integration tests/integration/workflow/test_p3_chat_audit.py -q` -> `1 passed`, exit 0, `task-4-pg.log`. Two `ainvoke` turns plus `_stream` persisted three distinct chat roots, three nested children, turn-specific message histories, session/creator ownership and root/child trace equality. No live-agent service suite ran.
5. Full required gates: `uv run pytest -m unit -q` -> `2647 passed, 237 deselected`, exit 0, `task-4-full-unit.log`; `make lint` -> all checks passed, exit 0, `task-4-lint.log`; `make typecheck` -> 0 errors/warnings, exit 0, `task-4-typecheck.log`.
6. `git diff --check` -> exit 0. Local commit output is `task-4-commit.log`.

## Self-review and concerns

- Checked one context creation per wrapper invocation, with no module-global session/context storage. Both invoke modes reach it; the test fake now forwards optional `run_ctx` rather than masking the new keyword. The checkpointer thread remains the session source even when the config includes user metadata.
- Checked registry remains the authority for `kind`, selected version, normalized inputs, trace and nested propagation. The guarded DB test verifies root/child ownership and trace on real LangGraph workers, including persisted turn input histories.
- Checked failure isolation for callable wrappers and existing sanitized logging. No public contract, schema, response, LLM, or memory behavior changed.
- Independent controller review remains pending. Live-service agent integration suites and actual Langfuse transport were outside Task 4 scope; Task 5 owns tracing.
