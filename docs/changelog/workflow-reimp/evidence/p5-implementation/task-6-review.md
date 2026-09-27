### Spec Compliance

- ✅ Spec compliant for Task 6: PUT forces a fresh draft before rendering (`app/workflow/store.py:327`); publish takes the shared ID and dependency locks before selecting truth, validating with `Phase.publish`, allocating, updating current rows/references, and committing once (`app/workflow/store.py:364–408`).
- ✅ Strict no_change validates equality with the immutable published snapshot and reuses its timestamp without a write path (`app/workflow/store.py:371–382`); the route skips registry publication (`app/workflow/api.py:1070`). Snapshot reads check hash, explicit status and identity (`app/workflow/store.py:590–611`).
- ✅ Versions use locked descending snapshot pagination and the five required fields (`app/workflow/api.py:1085–1108`); routes enforce admin/auth dependencies and distinct limit keys (`app/workflow/api.py:1030–1038`, `1111–1120`; `app/core/config.py:318–319`). Tests cover old published child pins after a new draft (`tests/unit/workflow/test_api_publish.py:112–127`).
- ⚠️ Cannot independently verify unchanged registry-refresh internals and host-wide auth/validation exception envelopes from this task diff. The route delegates to the existing refresh and dependencies; these remain controller/integration checks rather than Task 6 findings (`app/workflow/api.py:1036–1038`, `1072`, `1119–1120`). App pin selection and full pure-gate internals are separate tasks.

### Strengths

- Publication keeps all persistence before the sole commit, with rollback before any mirror write; post-commit cache failures cannot turn a committed publication into failure (`app/workflow/store.py:393–421`; `app/workflow/api.py:1070–1074`).
- Tests exercise real persisted definitions/snapshots, immutable comments and timestamps, corrupt snapshot refusal, exact no-write behavior, and coherent data at the one commit (`tests/unit/workflow/test_api_publish.py:55–109`, `130–152`, `201–222`).
- Focused outside-diff check: named risk was lock/transaction lifetime and stale dependency facts. Inspected `_workflow_lock`, `_lock_dependency_writes` and `_load_validation_context` (`app/workflow/store.py:140–217`, `615–660`). PostgreSQL exits roll back outstanding reads before advisory unlock, expire cached truth on entry, and load pinned dependency snapshots without acquiring another ID lock. No lock-order defect found.

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- None.

#### Minor (Nice to Have)

- `tests/integration/workflow/test_version_pinning.py:212`: the late-commit rollback test seeds a leaf with no references, so its reference-preservation claim is not directly exercised. A parent with an existing pinned reference, followed by an assertion of the unchanged reference rows after rollback, would strengthen this check. The implementation's shared transaction is correct by inspection; this is a test precision improvement.

### Assessment

**Task quality:** Approved.

**Reasoning:** The change follows the frozen state machine and transaction boundary, with no identified race, stale-write or no_change side-effect defect in the reviewed paths. The only issue is a nonblocking gap in how one rollback test demonstrates reference preservation.

- Checks: read the supplied diff once; recovered only the tool-truncated snapshot/import portion. No tests rerun and no code/branch changes. Read existing final logs: 14 PostgreSQL integration cases passed; 2,976 unit tests passed; 20 focused tests passed; lint passed; typecheck reported zero errors/warnings. No warning summaries appeared in the inspected final outputs.

### Scoped follow-up review: 220e957..e1a8986

**Spec Compliance:** ✅ Compliant. The test-only change addresses the prior Minor evidence gap without changing production scope.

**Task Quality:** Approved; the prior Minor finding is resolved. `tests/integration/workflow/test_version_pinning.py:247–259` establishes a published child and an existing parent draft pinned to that exact child version, recording full references, snapshots, current definition, and mirror. The injected commit function (`:262–269`) proves the pending published parent/snapshot exist and the reference row was replaced before raising the expected late failure. The exact exception match and `reached_commit == [True]` exclude early validation failure. Assertions (`:275–283`) establish exact restoration of original reference IDs/values, current definition, all snapshot columns and mirror bytes.

- Findings: none remaining in the scoped follow-up.
- Checks: read the supplied fix diff once and updated report; inspected existing follow-up logs confirming 15 PostgreSQL cases and 20 focused unit cases passed, lint passed, and typecheck reported zero errors/warnings. No tests rerun, outside-diff code inspected, or code/branch state changed.
