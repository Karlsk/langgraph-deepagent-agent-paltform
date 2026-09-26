# Task 2 — reference persistence and impact query

Status: implementation and required gates complete; awaiting independent task review. Base source commit `3050de8` (controller's later `b45c02b` changes evidence docs only). Work used the approved current checkout and the parent-owned isolated PostgreSQL container; no container was created or removed here.

## Scope and files

- Added `WorkflowReferenceAsset` with the unique direct-edge key, parent `ON DELETE CASCADE` foreign key, and both lookup indexes.
- Added exact `WorkflowReferenceImpact`, `rebuild_references(session, workflow_id)`, and `assert_deletable(session, workflow_id)` signatures in `app/workflow/store.py`. The rebuild loads the current structured definition and flushes the replacement projection without committing. Delete impact walks current roots and pinned immutable snapshots, verifies snapshot hashes and body identity, rejects absent/corrupt snapshots or missing pins, and returns sorted unique current first-hop locations. It never treats an empty projection as evidence of no references.
- Added additive migration `v8d4b0f5c3e2_add_workflow_reference.py` with down revision `u7c3a9e4b2d1`. Its downgrade removes only this table. Added Alembic model import.
- Added PostgreSQL reference and migration preservation tests. The preservation test holds a definition, two immutable versions, and an audit row across upgrade, downgrade, and upgrade.
- Adapted the older P3 metadata and timestamp migration fixtures to recognize exactly the new P4 revision and restore the incoming revision in teardown. `test_history_reset.py` imports the timestamp fixture and therefore needed no direct edit.
- Save/delete transaction hook installation remains Task 3. No public route or runtime behavior was changed here.

## TDD and verification

All logs below are in this directory. Every database command sourced `environment.sh` and the credential-bearing `database-environment.sh`; credentials were never printed or written to logs. The fixture and direct checks enforce the configured endpoint `127.0.0.1:15449`, database `workflow_fix01_test`, user `workflow_test`, and live database/user identity. `task2-final-db-identity.log` confirms the final revision is `v8d4b0f5c3e2`.

| Step | Command / evidence | Result |
| --- | --- | --- |
| Reference RED | `uv run pytest -m integration tests/integration/workflow/test_workflow_reference.py -q` · `task2-red-reference.log` | exit 1; 3 expected failures from absent model/services |
| Migration RED | `uv run pytest -m integration tests/integration/workflow/test_p4_reference_migration.py -q` · `task2-red-migration.log` | exit 1; requested revision absent |
| Initial GREEN | focused reference and migration tests · `task2-green-reference.log`, `task2-green-migration.log` | exits 0; 3 and 1 passed |
| Revision alignment | guarded one-step downgrade of temporary initial revision, rename to approved `v8d4b0f5c3e2`, guarded upgrade · `task2-revision-rename-downgrade.log`, `task2-revision-rename-upgrade.log` | exits 0; no data reset |
| Focused P4 | `uv run pytest -m integration tests/integration/workflow/test_workflow_reference.py tests/integration/workflow/test_p4_reference_migration.py -q` · `task2-final-focused-integration.log` | exit 0; 4 passed |
| Full unit | `uv run pytest -m unit` · `task2-unit.log` | exit 0; 2746 passed, 332 deselected |
| Broader integration RED | `uv run pytest -m integration tests/integration/workflow -q` · `task2-workflow-integration.log` | exit 1; 253 passed, 1 failed, 19 errors, all rooted in old fixtures rejecting exact new revision |
| Historical fixture GREEN | selected P3/timestamp/reset tests · `task2-green-historical-fixtures.log` | exit 0; 5 passed |
| Broader integration GREEN | `uv run pytest -m integration tests/integration/workflow -q` · `task2-final-workflow-integration.log` | exit 0; 273 passed |
| Static gates | `make lint`, `make typecheck`, focused `ruff format --check`, `git diff --check` · `task2-final-lint.log`, `task2-final-typecheck.log`, `task2-final-format-check.log` | lint/typecheck exit 0; 0 type errors; source/tests formatted; diff clean |

The final formatting of two historical fixture files followed the 273-pass run and changed whitespace only. An exploratory same-transaction test passed immediately against the implementation and was removed under the TDD rule; `task2-red-stale-relationship.log` preserves that observation.

## Self-review and handoff

- Contract: exact store signatures and DTO fields match §4.17; snapshot reads verify SHA-256, workflow ID, and version, with no current/body fallback. No `app.core` dependency was added in `app/workflow`.
- Transactions: `rebuild_references` uses caller transaction and flushes but does not commit/rollback; the rollback test proves projection rows disappear while the current-definition scan still finds a direct impact. `assert_deletable` performs no explicit write or transaction completion.
- Migration: the DDL adds only `workflow_reference`; the preservation test verifies old definition/version/audit data and downgrade isolation. No historical snapshot is updated. The table starts empty for existing parents; delete analysis remains authoritative because it scans current definitions and pinned snapshots. Task 3 must couple subsequent saves and deletes to this service and define any initial projection rebuild strategy for pre-existing valid parents.
- Scope: global cross-workflow transaction coordination and save/delete hooks are intentionally deferred to Task 3. There are no new DB containers, developer DB operations, network/LLM calls, or mirror paths outside test temporary directories.
- Residual concern: no concurrent write/delete behavior is claimed yet; Task 3 owns the PostgreSQL multi-connection competition test. The old migration test fixtures required the two minimal adaptations noted above because new head `v8d4b0f5c3e2` otherwise broke the full workflow suite.
