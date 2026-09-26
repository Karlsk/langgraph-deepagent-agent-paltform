### Spec Compliance

- ✅ **Scoped Task 2 implementation is compliant.** The table and migration match the frozen columns, foreign key, indexes, unique key, and revision (`app/models/workflow_definition.py:183`, `alembic/versions/v8d4b0f5c3e2_add_workflow_reference.py:10`). The exact public DTO and service signatures are present (`app/workflow/store.py:437`, `app/workflow/store.py:475`, `app/workflow/store.py:492`). Rebuild replaces only current direct edges and flushes in the caller's transaction (`app/workflow/store.py:477`); deletion impact scans current definitions and follows pinned snapshots, verifies hash and identity, fails on broken facts, and returns sorted first-hop locations (`app/workflow/store.py:455`, `app/workflow/store.py:497`, `app/workflow/store.py:513`). The PostgreSQL tests cover rollback, empty projection, old-version reachability, current-parent removal, and corrupt hash (`tests/integration/workflow/test_workflow_reference.py:14`, `tests/integration/workflow/test_workflow_reference.py:34`, `tests/integration/workflow/test_workflow_reference.py:48`). The migration preservation test keeps two versions and audit data across upgrade/downgrade (`tests/integration/workflow/test_p4_reference_migration.py:77`).
- ⚠️ **Task 3 dependency, not a Task 2 defect:** save/delete hook integration, concurrent cross-workflow coordination, and the strategy to rebuild projections for pre-existing parents remain unverified by this diff; Task 3 must supply them (`docs/changelog/workflow-reimp/spec-p4-subworkflow-contract.md:132`, `docs/changelog/workflow-reimp/spec-p4-subworkflow-contract.md:160`, `.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-2-report.md:12`).
- ⚠️ **Environment-process exception for the controller to confirm:** the brief requested a new Task 2 PostgreSQL container, while the implementer reports using the parent's already isolated container (`.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-2-brief.md:11`, `.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/task-2-report.md:3`). The migration fixture itself guards the exact endpoint and live database/user identity before mutation (`tests/integration/workflow/test_p4_reference_migration.py:43`); container creation/ownership is outside the code diff.

### Strengths

- The snapshot reader validates SHA-256 before parsing and then checks the body ID/version; its errors avoid returning the stored body (`app/workflow/store.py:455`). The traversal reports the current root's first-hop node even when the intermediate current version has changed (`app/workflow/store.py:523`, `tests/integration/workflow/test_workflow_reference.py:34`).
- The DDL is additive and its downgrade drops only the new projection table (`alembic/versions/v8d4b0f5c3e2_add_workflow_reference.py:16`, `alembic/versions/v8d4b0f5c3e2_add_workflow_reference.py:36`). Historical migration fixtures recognize precisely the new revision and restore their incoming revision (`tests/integration/workflow/test_p3_meta_migration.py:17`, `tests/integration/workflow/test_workflow_timestamp_migration.py:21`).

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- None.

#### Minor (Nice to Have)

- `tests/integration/workflow/test_workflow_reference.py:48`: the test named “missing or corrupt snapshot” exercises only a hash mismatch. Add focused missing-snapshot, mismatched body ID/version, and unpinned historical-node cases when extending Task 3 tests, so each fail-closed branch in `app/workflow/store.py:462` and `app/workflow/store.py:470` stays protected against regression.

### Assessment

**Task quality: Approved.** The task-scoped behavior is clean and reviewable; the one test gap is minor. The Task 3 integration boundary and container exception above need controller tracking.

**Checks:** Read the supplied Task 2 diff once in passes, plus focused checks of the existing structured-definition loader/upsert (`app/workflow/store.py:295`, `app/workflow/store.py:377`) because cached ORM relationships could have made a same-transaction rebuild stale. A focused in-memory two-direction upsert/rebuild check produced the expected empty then populated projection; no repository files were changed by that check. Archived gates report 4 focused PostgreSQL tests, 273 workflow integration tests, 2,746 unit tests, clean lint/format, and zero type errors (`docs/changelog/workflow-reimp/evidence/p4-implementation/task-2/task2-final-focused-integration.log:2`, `docs/changelog/workflow-reimp/evidence/p4-implementation/task-2/task2-final-workflow-integration.log:5`, `docs/changelog/workflow-reimp/evidence/p4-implementation/task-2/task2-unit.log:143`, `docs/changelog/workflow-reimp/evidence/p4-implementation/task-2/task2-final-typecheck.log:2`). No new full suite was run.
