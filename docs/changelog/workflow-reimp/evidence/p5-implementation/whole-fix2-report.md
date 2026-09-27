# P5 whole-review remediation, second pass

Date: 2026-09-27  
Base commit: `6aba94a416b37ab67a1e80bc6b2438c58e89104e`  
Code commit: `94e28f46b8e20899c021701f817620d310feda2c`

## Changes

1. Workflow AgentApp publication now transfers its request Session to an AnyIO worker for the complete transaction guard, PostgreSQL assigned-XID probe, and read-transaction rollback. The handoff is serialized: the event loop does not touch that Session while the worker owns it, and `abandon_on_cancel=False` keeps the request Session alive until worker completion. Publication still uses a separate worker-owned Session for the shared workflow-ID advisory lock, exact snapshot selection, validation, App commit, and refresh. Pending ORM writes, explicit transactions, externally owned transactions, and flushed PostgreSQL writes retain their rejection rules. The deepagents branch is unchanged.
2. Historical App publish validation now traverses only explicitly pinned snapshot keys and builds a partial context. Missing or invalid pinned children remain unavailable so `Phase.publish` validation emits root-located issues; an unpinned/invalid historical config additionally emits `SUBWORKFLOW_CONFIG_INVALID` at the root node's `config/version`. It never substitutes a current, newer, or older child. Corrupt root snapshots still fail in the existing integrity loader before this step.

Changed files: `app/services/agents/agent_apps_service.py`, `app/services/agents/workflow_bridge.py`, `tests/integration/workflow/test_p5_agent_app_pin.py`, `tests/unit/agents/test_publish_workflow_app.py`.

## RED → GREEN

- PostgreSQL-path event-loop test delayed the request Session's `connection()` probe or `rollback()` by 300 ms. Before the fix, both parameterized cases failed the `< 0.15 s` responsiveness assertion: `0.3149893330410123 s` and `0.31336412497330457 s`. After worker handoff, both passed: `2 passed`.
- Two hash-valid legacy roots pointed to a newer available child version while their own child config was either unpinned or explicitly pinned to a missing older version. Before the fix, both tests failed because the App error was respectively `stored subworkflow version must be pinned` and `workflow version snapshot not found`, with no code or root field. After partial-context validation, both passed: `2 passed`. The tests also assert the App remains draft with a null workflow pin.

## Final verification

- Focused AgentApp unit file: `20 passed`.
- Focused PostgreSQL App pin, migration, and lock-order file: `7 passed`.
- Full unit suite: `3014 passed, 398 deselected`.
- Full guarded PostgreSQL workflow and agent integration suite: `371 passed`.
- `make lint`: `All checks passed!`.
- `make typecheck`: `0 errors, 0 warnings, 0 informations`.
- `git diff --check`: clean before commit.

The isolated PostgreSQL database was accessed using the approved local socket escalation; no external service or real LLM was used. Coverage instrumentation was not rerun for this scoped remediation. The spec and README acceptance status were not changed. This report is local because `.superpowers/` is Git-ignored.
