# P3 Task 1 implementation report

Base: `d4564e8` on `workflow-reimp`. Scope: detached P3 audit data, additive node metadata migration, and isolated PostgreSQL test guards.
Commit: `91f17de feat(workflow): add node audit metadata column`. Final Git worktree is clean.

## Changes

- `app/workflow/ports.py`: add `RunContext.input_data` and `NodeMeta.meta` with independent `field(default_factory=dict)` values. Existing `RunRecorder` signatures remain unchanged.
- `app/models/workflow_run.py`: add `WorkflowNodeRunAsset.meta` as a nonnullable JSON column with independent ORM default and SQL default `{}`.
- `alembic/versions/u7c3a9e4b2d1_workflow_node_run_meta.py`: add/drop only `workflow_node_runs.meta`, based on actual former head `s6b9d3f0a5c2`. No table rebuild, index, data rewrite, or run-level meta.
- `tests/unit/workflow/test_ports_p3.py` and `tests/unit/db/test_workflow_db_migration.py`: cover independent defaults and ORM column shape.
- `tests/integration/workflow/test_p3_meta_migration.py`: guard configured host, port, database, user and live database/user; seed recognizable run/node rows; assert IDs, status, inputs, outputs and empty metadata survive upgrade plus downgrade/upgrade; restore incoming revision and remove test rows.
- `tests/integration/workflow/conftest.py`: check exact endpoint and live database/user before fixture cleanup, always dispose the engine.
- `tests/integration/workflow/test_workflow_timestamp_migration.py`: use port 15449, retain live identity guard, accept the new head, restore its incoming revision even after test failure, and verify `meta` is available after restoring u7.

## TDD evidence

- RED: `uv run pytest -m unit tests/unit/workflow/test_ports_p3.py -q` — 2 failed as expected: missing `NodeMeta.meta` and `RunContext.input_data`.
- RED: `uv run pytest -m unit tests/unit/db/test_workflow_db_migration.py::test_node_run_meta_has_detached_empty_default -q` — 1 failed as expected: missing ORM `meta`.
- RED on guarded disposable PostgreSQL: `uv run pytest -m integration tests/integration/workflow/test_p3_meta_migration.py -q` — 1 failed as expected: Alembic revision `u7c3a9e4b2d1` was absent.
- GREEN: focused unit tests — 3 passed. Migration integration — 1 passed.

## Final verification

- `uv run pytest -m unit -q` — **2618 passed, 229 deselected**.
- `make lint` — **All checks passed** (rerun after final fixture hardening).
- `make typecheck` — **0 errors, 0 warnings** (rerun after final fixture hardening).
- `uv run pytest -m integration tests/integration/workflow/test_workflow_timestamp_migration.py tests/integration/workflow/test_p3_meta_migration.py -q` — **4 passed** after final fixture hardening, serially on the isolated database.
- `uv run pytest -m integration tests/integration/workflow/test_sync_api.py::test_same_hash_does_not_replace -q` — **1 passed**, exercising the strengthened shared `pg_engine` fixture.
- With the disposable database temporarily at u7, `uv run pytest -m integration tests/integration/workflow/test_workflow_timestamp_migration.py -q` — **3 passed**, exercising restoration of an incoming new head and the usable metadata column.
- `uv run alembic current` — **u7c3a9e4b2d1 (head)** on the task-owned disposable `127.0.0.1:15449/workflow_fix01_test`, left there for Task 2.
- `git diff --check` — clean.

All real database commands were run with formal sandbox escalation. Tests used the sourced `test-env.sh`; no ambient database or other container was touched. Self-review found and corrected a fixture cleanup path that could reference an unset incoming revision if the live identity guard failed. No outstanding concerns in this task's scope.
