# Task 6 implementation report

Status: DONE. TC-P3-06 implemented on `workflow-reimp`; independent review belongs to the controller. No P3 final-acceptance claim.

## Behavior and interfaces

- One host-private SQLModel expression `_visible_runs_stmt(user: User) -> SelectOfScalar[WorkflowRun]` is the authorization source for all four query forms. Admin allowlist returns all runs. Other users get only actual NULL-session runs or runs whose session ID is selected from `Session.user_id == user.id`. `created_by`, root ancestry, missing sessions, and deleted sessions cannot grant ownership.
- `_query_workflow_runs(db, user, workflow_id, root_run_id, page, page_size)` applies this expression before workflow filtering, count subquery, paging, and projection. Omitted root preserves the existing `PageResult` fields/defaults/limits and newest-first order (stable id tie-break). Root queries authorize the root against the workflow path, reject missing/unauthorized/non-root anchors with the same 404, then return all individually authorized rows sharing that root, including mixed-workflow descendants. Tree rows are ordered by `created_at, id`; old pagination does not truncate them.
- `_query_session_runs(db, user, session_id)` powers authenticated/rate-limited `GET /runs?session_id=`. Its `data` is a complete chronological array across workflows, with lineage fields enabling per-root grouping. Unknown/inaccessible sessions return an empty array. Missing-parent records remain individually readable when their own session is authorized; missing roots remain 404 even if a descendant exists.
- `_query_run_detail(db, user, workflow_id, run_id)` authorizes the run before node reads. Detail preserves input/output/legacy logs and adds the definition snapshot plus full `nodes`, ordered by `started_at NULLS LAST, id`. `_node_run_to_detail` explicitly projects `id, run_id, node_key, node_type, attempt, iteration_index, sub_run_id, status, inputs, outputs, error, span_id, started_at, finished_at, duration_ms, tokens, meta`.
- Summary projection adds `root_run_id, parent_run_id, parent_node_key, session_id, trace_id, workflow_version, kind, mode, trigger`. Existing host envelope and metadata behavior remain unchanged. No new engine or public recorder DTO/signature. Existing host `PageResult` remains the flat response DTO; OpenAPI now documents the tree/list union for the workflow runs endpoint.
- All SQL and ORM projection work is inside a threadpool adapter; routes retain `get_db_session`, `get_current_user`, and `workflows_detail` limiting. DB errors use lowercase structured exception logs and an HTTP 503 host envelope. `/runs` has a distinct top-level path and cannot be captured by `/workflows/{workflow_id}`.
- Every old flat-list response produced by the handler includes `Deprecation: true`, including DB-error responses. Optional `Settings.WORKFLOW_RUNS_SUNSET_AT` uses `parse_http_date_from_env(env_key) -> datetime | None`; absent/empty is None, configured values must be canonical IMF-fixdate GMT with matching weekday. There is no generated deadline. Tree/session/detail endpoints do not get the old-list deprecation header.
- Existing recorder-only execute regression now sends a declared nonempty input and proves exactly one completed root row, creator, actual inputs, lineage, and legacy execution-log serialization matching response metadata. No additional writer was introduced.
- P3 spec §8.1 documents exact shapes, authorization/orphan behavior, fixed-date format/example, and one-version-cycle retention without claiming final acceptance.

## TDD evidence and verification

Every command below used this environment prefix:

```sh
source .superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh
```

All redirected commands captured `run_status=$?` immediately after pytest/make, displayed their log, and exited with that status. The reported exit codes are the tested command's actual exit codes. PostgreSQL commands received formal execution escalation and used the existing guarded `pg_engine` fixture: explicit URL tuple `postgresql / 127.0.0.1 / 15449 / workflow_fix01_test / workflow_test` and live `current_database()/current_user` verification before destructive setup. No ambient DB, other container, real LLM, or live telemetry was used.

| Stage | Exact command after environment prefix | Result | Evidence |
|---|---|---|---|
| RED | `uv run pytest -m unit tests/unit/workflow/test_api_runs_p3.py tests/unit/workflow/test_api.py -q` | exit 1; 31 failed, 200 passed | `task-6-red.log` |
| PG RED | `uv run pytest -m integration tests/integration/workflow/test_p3_runs_api.py -q` | exit 1; 1 failed | `task-6-pg-red.log` |
| GREEN | `uv run pytest -m unit tests/unit/workflow/test_api_runs_p3.py tests/unit/workflow/test_api.py -q` | exit 0; 231 passed | `task-6-green.log` |
| Final PG GREEN | `uv run pytest -m integration tests/integration/workflow/test_p3_runs_api.py -q` | exit 0; 1 passed | `task-6-pg-green.log` |
| Full unit | `uv run pytest -m unit` | exit 0; 2688 passed, 249 deselected | `task-6-fullunit.log` |
| Lint | `make lint` | exit 0; All checks passed | `task-6-lint.log` |
| Typecheck | `make typecheck` | exit 0; 0 errors, 0 warnings | `task-6-typecheck.log` |
| Coverage/final focused | `uv run pytest -m unit tests/unit/workflow/test_api_runs_p3.py tests/unit/workflow/test_api.py -q --cov=app.workflow.api --cov=app.core.config --cov-report=term-missing --cov-report=json:.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/task-6-coverage.json` | exit 0; 231 passed; API 89%, config 84%, combined 87% | `task-6-coverage.log`, `task-6-coverage.json` |

All evidence paths are relative to this report directory. Final passing outputs have no warnings. Initial RED exposed owner count/row leakage, missing tree/session/detail shape, ignored invalid Sunset config, and SQL on the async event-loop thread. PG RED independently showed `total == 5` where the owner must see 2. During GREEN iteration, the test harness was corrected to reset shared rate-limit counters per client and declare the added execute-test input; production static errors were fixed by typed `col(...)` expressions, and the inert fixture hash was annotated. Final full-unit/lint/typecheck were run after those corrections.

## Self-review and scope

- Reviewed complete diff and `git diff --check`; verified no second persistence writer or recorder signature change.
- Authorization coverage includes owner A, owner B, admin, forged display creators, wrong workflow IDs, guessed roots/children, a foreign-session child under an owned root, missing/deleted session rows, missing parent, actual NULL-session runs, filtered pagination totals, and deterministic ordering.
- Root trees deliberately return flat lineage-bearing arrays as permitted by the frozen parent + nested-run-list contract. Arrays can be assembled into trees without hiding cross-workflow descendants.
- Complete tree/session responses are intentionally not paginated; the legacy flat endpoint alone retains its existing paging contract. This is the approved scope, not a new pagination policy.
- No unresolved issue. Existing `api.py` is large; this task kept the private run-query helpers together and did not restructure unrelated routes. No frontend, schema migration, scheduler, real-service integration, push, or merge.

## Files changed

- `app/workflow/api.py`
- `app/core/config.py`
- `tests/unit/workflow/test_api_runs_p3.py` (new, unit marker)
- `tests/integration/workflow/test_p3_runs_api.py` (new, integration marker)
- `tests/unit/workflow/test_api.py`
- `docs/changelog/workflow-reimp/spec-p3-audit-run-tree.md`

Local commit: `57a3d98 feat(workflow): expose authorized run trees` (commit operation exit 0).
