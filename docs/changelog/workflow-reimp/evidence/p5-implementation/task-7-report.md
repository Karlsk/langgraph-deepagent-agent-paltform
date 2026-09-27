# Task 7 report — AgentApp published workflow pin

## Outcome

Implemented TC-P5-05 AgentApp pinning in the authorized Task 7 scope. Added nullable `AgentApp.workflow_version` and additive migration `w9e5c1a7f3d4` (parent `v8d4b0f5c3e2`), with no backfill. Workflow App publication reloads the App under the shared workflow ID lock, verifies/selects the latest immutable published chat snapshot, and commits the pin, status, fingerprint, and association invalidation together. Pending writes are rejected without discarding caller edits.

Both published and runtime cache identities include workflow ID, selected version, and snapshot body hash. A new same-content version changes identity; old Apps retain their existing pin. Deepagents fingerprint computation remains unchanged. Legacy NULL pins, missing published chat snapshots, corrupt snapshots, and deleted current workflow IDs fail closed. Runtime lookup refreshes the current identity even if its Session previously cached a now-deleted row.

Added `execute_pinned_host_workflow(workflow_id, version, payload, *, run_ctx=None) -> RunResult`. It uses a fresh host Session, verifies the root, loads the pinned descendant closure through P4 loaders, closes the DB read/lock scope, and executes the isolated selected-version scope with existing tracing. Existing `execute_host_workflow` remains current-definition execution.

## TDD evidence

All commands used the supplied offline test environment (`APP_ENV=test`, tracing disabled, UV no-sync/offline and temporary cache, supplied local tiktoken cache); no real LLM or external network calls occurred.

- RED: `uv run pytest -q tests/unit/agents/test_publish_workflow_app.py`: **7 failed, 4 passed**. Missing `workflow_version`, absent lock-scoped commit, missing/corrupt/deleted snapshot publication wrongly succeeded.
- RED: `uv run pytest -q tests/unit/agents/test_workflow_bridge.py tests/unit/agents/test_workflow_runtime.py`: **3 failed, 26 passed**. Missing pinned entry point; old runtime proceeded into unrelated model lookup instead of rejecting NULL/deleted pins.
- Additional self-review RED: `uv run pytest -q tests/unit/agents/test_publish_workflow_app.py::test_snapshot_lookup_rechecks_current_identity_after_external_deletion`: **1 failed**, `DID NOT RAISE ValueError`. Fixed by forcing current-row refresh rather than trusting the Session identity map.
- GREEN targeted: `uv run pytest -q tests/unit/agents/test_publish_workflow_app.py tests/unit/agents/test_workflow_bridge.py tests/unit/agents/test_workflow_runtime.py tests/unit/agents/test_runtime.py --cov=app --cov-report=json:/private/tmp/task7-cov.json`: **96 passed**. Diff executable-line coverage: **65/69 = 94.2%** across changed service code (publish 23/27, bridge 26/26, runtime 16/16). Coverage-only run reported existing SQLite connection ResourceWarnings; normal required unit run had no warning summary. An initial module-specific coverage source invocation triggered a third-party Pydantic import-probe error; switching coverage collection to the package root resolved it without product changes.
- GREEN full unit: `uv run pytest -m unit -q`: **2988 passed, 389 deselected** in 59.57s.
- GREEN real PostgreSQL: `uv run pytest -q --tb=short tests/integration/workflow/test_p5_agent_app_pin.py`: **5 passed** in 8.67s. Four tests observe actual blocked advisory locks for PUT/publish × App-first/workflow-first and assert exact serial-order pins plus old App retention. Fifth tests downgrade/upgrade preservation of existing workflow and deepagents App fields and NULL pins.
- `make lint`: **All checks passed**.
- `make typecheck`: **0 errors, 0 warnings, 0 informations**.
- `git diff --check`: passed.

## PostgreSQL safety and final state

Only the authorized disposable database (`127.0.0.1:15449`, database `workflow_fix01_test`, user `workflow_test`) was used. Existing fixture verifies configured URL and live database/user identity before mutation. Initial sandbox connection was denied; an approved escalation allowed the exact guarded local tests. Credentials are excluded from this report and committed files.

The new integration fixture saves its incoming Alembic revision, applies only v8↔w9, and restores the incoming revision. After final tests, an independent identity-checked read-only query confirmed **`v8d4b0f5c3e2`**. No production/development database was touched.

## Scope and files

- `app/models/agent_assets.py`
- `app/services/agents/agent_apps_service.py`
- `app/services/agents/workflow_bridge.py`
- `app/services/agents/runtime.py`
- `alembic/versions/w9e5c1a7f3d4_agent_app_workflow_version.py`
- `tests/unit/agents/test_publish_workflow_app.py`
- `tests/unit/agents/test_workflow_bridge.py`
- `tests/unit/agents/test_workflow_runtime.py`
- `tests/unit/agents/test_runtime.py` — controller explicitly authorized the narrowly updated existing wrapper-runtime test fixture; original runtime/history assertions retained, NULL rejection separately covered.
- `tests/integration/workflow/test_p5_agent_app_pin.py` — controller explicitly authorized this real PostgreSQL concurrency/migration test addition.
- This report.

## Self-review and Task 8 handoff

Reviewed complete diff and removed unrelated formatter changes. Fixed stale identity-map deletion behavior, preserved clean-session guard semantics, and avoided the pre-existing association helper's internal commit by including association invalidation in the same App publication transaction.

Task 8 consumes `execute_pinned_host_workflow` and may use `_load_published_chat_snapshot` to read the exact same immutable root memory policy. Task 8 must capture the fixed workflow version in the compiled chatflow closure; do not read mutable `runtime.app_cfg.workflow_version` on each turn. Chatflow graph wiring is intentionally unchanged in this Task 7 boundary, as confirmed by the controller. Existing task/current-definition callers continue to use `execute_host_workflow`.

No implementation blockers remain. Coverage instrumentation warnings/import-probe retry are described above; required final gates pass. No push, merge, deployment, or worktree was performed.

## Commit

`758559b feat(agents): pin workflow apps to published snapshots` (10 authorized source/test/migration files). This handoff report remains in the repository's ignored `.superpowers` workspace, consistent with existing task reports.
