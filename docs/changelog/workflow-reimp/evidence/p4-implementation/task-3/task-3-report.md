# P4 Task 3 implementation handoff

Source: `3ef398b`, existing approved `workflow-reimp` checkout. Delivered commit: `da66132` (`feat(workflow): validate and pin subworkflows atomically on save`), 20 files changed. Commit exited 0; task3-commit.log preserves output. Tracked/untracked worktree status is clean after commit (ignored evidence is retained). Contract: CONTRACT-v2 v2.5.0 and spec-p4-subworkflow-contract. Scope: TC-P4-01/02/04/05/06 save validation, persistence, reference coordination; Tasks 4/5 runtime pin/deadline work is not implemented here. Independent review is owned by the parent and remains the next gate.

## Changes

- Pure validation prepares a deep copy, selects an omitted direct pin from supplied latest-version facts, synchronizes outputs before structure/contract/ref checking, and returns structured pin warnings. Invalid config/facts produce located issues without leaking configuration. Inputs mappings enforce required/default/extra keys, static types and reference source types, including recursively nested values. Source definitions and facts remain unchanged.
- Actual selected historical paths are checked for current+snapshot existence, snapshot identity, kind, explicit historical pins, structure/node/ref/mapping validity, cycles by workflow ID, and root-inclusive depth. Historical diagnostics point at the current parent's first-hop config rather than inventing fields in the current parent. Direct mapping diagnostics retain precise key paths.
- Store loads facts and performs validation/normalization, current replacement, immutable snapshot creation and direct reference projection in one transaction. Reference rebuild failure rolls back all writes; mirrors publish only after commit. ORM relationships are expired after replacement so projection reads cannot reuse stale node collections. Mirror and pin warnings coexist in the successful result.
- Every definition/version-changing store path, including standalone snapshot saves and deletion, uses the existing single-ID lock followed by transaction lock `pg_advisory_xact_lock(1347243059, 4)`. No child-ID lock is acquired under the dependency lock. Deletion runs authoritative `assert_deletable` under that coordination and does not alter cache/mirror on rejection.
- API keeps worker execution, guards, authentication, rate limiting and lazy compilation. Store-controlled rejection projects to 422 issues and 409 referenced_by; no engine exception leaf was introduced. Host settings require positive `WORKFLOW_SUBWORKFLOW_MAX_DEPTH` (default 3), injected into both save and the existing registry constructor.
- Added Task 2 follow-up coverage for missing snapshot, wrong snapshot body workflow ID/version, and unpinned historical nodes. Hash-corruption/current-existence cases are also retained.

## Existing projection strategy (§4.17)

The existing host startup worker now calls `_rebuild_existing_references` in its owned Session. It enumerates current IDs, locks each parent separately in the required single-ID → dependency transaction order, rechecks existence, rejects unpinned or otherwise invalid current parents, validates selected facts, and rebuilds only that parent's direct reference projection. Each parent commits independently; malformed parents roll back independently and log only `workflow_reference_rebuild_rejected` plus workflow ID. Raw Pydantic errors/config/secrets are never emitted by this diagnostic. DB failures propagate and abort startup availability.

This does not assign versions, normalize current rows, rewrite mirrors, modify immutable snapshots, or silently re-pin old definitions. Invalid old parents need a normal PUT; deletion continues its authoritative scan and fails closed independently of projection completeness. Real PostgreSQL tests cover existing legal parents, bad-parent isolation and redaction, idempotence, and coordination with simultaneous saves. This was approved by the parent as the minimal host startup integration; migration itself still adds schema only. No user database was accessed or backfilled.

## Compatibility and frozen boundaries

- Public `save_definition(...)->Path`, `save_version_snapshot`, load/delete/reference DTO signatures remain unchanged. Private `_SaveResult` adds `pin_warnings`, `_save_definition_committed` and `_save_and_reload` accept defaulted keyword depth. `_SaveValidationRejected` and `_ReferencedWorkflowError` are private host-control `ValueError` results.
- ValidationContext adds only the approved `workflow_versions` and `max_nesting_depth` fields; issue codes add the two approved subworkflow codes. No `app.core` import was added to engine validation/store. Settings and startup wiring remain in the host boundary; API is the existing allowed adapter.
- Existing tests now supply real child facts and valid task outputs instead of relying on the former nesting stub. Old P3 chat audit/tracing fixtures intentionally represent pre-P5 stored data with `input.messages`. The explicit test-only `seed_legacy_chat_definition` creates consistent current rows, rendered body, hash and a fresh snapshot together using existing low-level writers, with explicit child pin 1; it never edits existing snapshots. Production save still rejects those inputs. All original audit/kind assertions remain.
- The Fix01 cross-worker runtime test still expects latest child output after a child update because Task 4 has not landed. **Task 4 must replace this assertion with actual pinned historical output. This is not evidence of P4 runtime conformance and is not a final acceptable runtime behavior.** Its ordinary deletion now asserts rejection; an explicit out-of-band corruption fixture preserves the original missing-child failure/cache-eviction assertion.

## TDD and command evidence

All logs below live beside this report. Unit commands source `environment.sh`; PostgreSQL commands additionally source `database-environment.sh` and run with normal sandbox escalation. Committed evidence is credential-redacted; see the parent archival note below. The existing endpoint/live identity guards stay in place; only the parent-owned dedicated test DB (`127.0.0.1:15449`, `workflow_fix01_test`, `workflow_test`) is used, incoming/final migration head `v8d4b0f5c3e2`. Parent owns cleanup.

| Command / phase | Log | Result |
|---|---|---|
| `uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py -q` initial RED | task3-red-validation.log | 25 failed, 2 passed; missing pure behavior. Early shell wrapper returned its tail command status (0), not pytest's status; failure summary is retained and not claimed as a successful test. |
| same initial GREEN | task3-green-validation.log | 27 passed, exit 0 |
| `uv run pytest -m integration tests/integration/workflow/test_p4_save_contract.py -q` first sandbox attempt | task3-red-save.log | 9 setup errors: loopback denied; environment failure, **not behavioral RED** |
| same real PG RED with escalation | task3-red-save-pg.log | 9 failed; missing store/API/concurrency behavior. Three response assertions initially used the wrong envelope level, subsequently corrected to `data.metadata`; those assertion mistakes are not counted as missing product behavior. |
| pure validator boundary RED/GREEN | task3-red-validator-boundaries.log / task3-green-validator-boundaries.log | 2 failed/28 passed → 30 passed, failure covered dependent output noise and unchecked historical mappings |
| selected historical content RED/GREEN, same pure test file | task3-red-historical-content.log / task3-green-historical-content.log | 2 failed/38 passed → 40 passed, missing historical entry and Python main checking fixed; missing-current/snapshot regressions were initially green and retained |
| `uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py::test_nested_historical_mapping_contract_is_validated -q` | task3-red-historical-location.log | 1 failed, exit 1: root location incorrectly included descendant mapping key |
| full pure file after locator fix | task3-green-historical-location.log | 40 passed, exit 0 |

Intermediate full-suite fixture reconciliation is preserved in task3-unit-first.log (21 failed/2752 passed), task3-green-fixtures.log (421 passed), task3-integration-first.log (14 failed/272 passed), task3-green-roundtrip.log, task3-green-integration-fixtures.log, and task3-post-review-pg.log (16 passed, including preserved missing-child failure regression). No test was skipped or assertion discarded to bypass the save contract. task3-final-focused-pg.log has 19 passing reference/save/migration/concurrency tests at its earlier snapshot. Later complete integration runs include them all and additional cases.

Coverage experiments `--cov=app.workflow.validation` / related named module sources eagerly imported model modules, causing duplicate metadata/Pydantic collection errors; task3-coverage-unit-collection-error.log and task3-coverage-integration-collection-error.log preserve these instrumentation failures (not behavior RED). Switching instrumentation to directory `--cov=app` resolved collection without production workarounds.

## Final snapshot gates

Final commands after the historical-location fix:

```text
COVERAGE_FILE=<evidence>/.coverage.task3.unit uv run pytest -m unit --cov=app --cov-report= -q
COVERAGE_FILE=<evidence>/.coverage.task3.integration uv run pytest -m integration tests/integration/workflow --cov=app --cov-report= -q
make lint
make typecheck
uv run ruff format --check <all 19 changed Python files>
git diff --check
```

Final unit: **2786 passed, 351 deselected, 372 warnings**, exit 0 (105.35s). Final workflow integration: **292 passed**, exit 0 (90.48s). Lint: exit 0, all checks passed. Typecheck: exit 0, 0 errors/warnings/informations. Format: exit 0, 19 files already formatted. Diff whitespace check: exit 0. Logs: task3-verified-unit.log, task3-verified-integration.log, task3-final-lint.log, task3-final-typecheck.log, task3-final-format.log, task3-coverage.log and task3-changed-coverage.log. Final read-only live DB identity/head guard: exit 0, `v8d4b0f5c3e2` retained (task3-final-database.log).

Combined final coverage (`coverage combine --keep` followed by `coverage json` and `coverage report`): touched production modules 92% overall; validation 98%, store 90%, API 96%, host bridge 98%, config 88%, main 64% (unrelated startup lines dominate the last file). Added/changed executable lines relative to `3ef398b`: **242/250 = 96.80%**. Final JSON is task3-coverage.json. The separate prior summary of 95.53% referred to the earlier snapshot and is superseded. These are line-coverage measurements, not a claim of exhaustive interleaving coverage.

Earlier coverage runs task3-final-unit.log / task3-final-integration.log passed 2782 unit and 292 integration, before the four historical-content cases and locator fix. task3-final-unit-default.log is also that earlier snapshot: 2782 passed without coverage and without warning output. They are not the final snapshot evidence.

## ResourceWarning investigation

The broad coverage runs reveal SQLite ResourceWarnings; do not interpret the green exit as globally warning-free. A baseline source archive of `3ef398b` in `/private/tmp/p4-task3-warning-baseline` reproduced them with:

```text
COVERAGE_FILE=<temporary>/.coverage .venv/bin/python -X tracemalloc=5 -m pytest -m unit tests/unit/agents/test_mcp_stdio_registry.py tests/unit/agents/test_publish_workflow_app.py --cov=app --cov-report= -W always::ResourceWarning -q
```

task3-warning-baseline.log: 21 passed, 12 captured warnings plus shutdown warnings, SQLite connections allocated through SQLAlchemy pool. These two untouched baseline fixtures close Sessions but omit engine disposal. Adding only `engine.dispose()` to those two **temporary archive** fixtures and rerunning the same command yielded 21 passed with zero warnings (task3-warning-baseline-dispose-experiment.log). No unrelated workspace fixture edits or global warning suppression were made.

The touched API fixture already has `finally: engine.dispose()`. The current API+pure validation focused coverage run with `-W error::ResourceWarning` yielded 234 passed with no warnings (task3-warning-current-fixtures.log). This establishes a concrete existing warning source and rules out that touched fixture slice; it does not individually attribute every warning in the full suite. The broader old fixture cleanup remains outside this Task 3 scope for reviewer awareness.

## Self-review and handoff

- Reviewed preparation order, transaction rollback, post-commit mirror publication, cache behavior on rejection, selected-history checks, path-local cycle/depth calculation, and fixed private lock namespace/order across current save/delete/snapshot/startup paths.
- Real concurrency tests use separate connections and Events plus server `pg_locks` evidence of a pending advisory lock. They verify parent-save-first blocks then rejects child deletion, delete-first makes parent save reject, and cross-saves are decided by actual pinned paths rather than a latest-ID graph. Future waits are bounded and release Events in `finally`.
- Startup rebuild and snapshot saves participate in the same coordination. Current definition replacement expires old relationships before rebuilding projection. Unknown plugins remain deferred to execution, not compiled on save.
- No runtime snapshot binding, absolute deadline, child runner or observer implementation is claimed. Parent must hand the Fix01 pin-output assertion to Task 4. No docs/progress/contract edits were made by this implementer; this ignored evidence report is for parent archival.
- Known limitations: existing broad-suite SQLite fixture warnings described above, and remaining Tasks 4/5 runtime work. No known Task 3 correctness defect remains after the documented fixes; independent review is still required.

## Independent review fix round 1 — I1

Base `da66132`; fix commit **`4e71349d966bd961ce7986d5e4016076bf0d0408`** (`fix(workflow): validate historical refs against pinned outputs`), commit exit 0, four files changed. Only the parent's pre-existing untracked evidence directory remains in worktree status. Independent review found that the historical-path checks still trusted stale stored subworkflow-node output declarations before checking refs/contracts. The earlier self-review claim above is superseded by this finding and the correction below. The actual reproducer was a child snapshot claiming a descendant output is `list` and passing it to LLM messages, while the explicitly selected descendant snapshot declares `str`.

Fix: `check_nesting.visit` deep-copies each historical parent and copies full output FieldDefs from its explicitly selected descendant snapshots into that temporary view before structure/contract/ref validation. Missing or invalid configs are not repaired, historical pins are not inferred, and no source fact is mutated. Existing traversal retains its specific config/missing-fact errors and maps historical issues to the current first-hop config. No persistence, API, lock, signature or runtime implementation changed.

Tests add a shared historical fixture builder, pure stale-output rejection and valid-list counterpart (both assert source parent/context immutability), plus a real API rejection test. The API fixture seeds consistent legacy current rows and a fresh immutable snapshot through existing low-level writers exactly once, without editing historical snapshots. The rejected PUT is checked for 422 `REF_TYPE_INCOMPATIBLE`, `nodes/0/config`, no successful pin warnings, and exact unchanged contents of current definitions/nodes/edges, snapshots, references and all mirror bytes.

All fix logs use the independent `task3-fix1-*` prefix and do not overwrite original gates. Commands source the same environment scripts. PostgreSQL commands use `--tb=short`, normal escalation and the existing dedicated live-identity fixture guards. Credential scanning records zero matches for every completed fix log in task3-fix1-redaction-manifest.txt; no connection secrets were displayed.

| Command | Evidence | Result |
|---|---|---|
| `uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py -k historical_refs --tb=short -q`, first fixture | task3-fix1-red-unit.log | exit 1, 2 failed; root output fixture incorrectly still requested `value` instead of the selected child's `response`, yielding OUTPUT_KEY_UNPROJECTED. **Not the valid I1 RED.** |
| `uv run pytest -m integration tests/integration/workflow/test_p4_save_contract.py -k stale_historical --tb=short -q`, first fixture | task3-fix1-red-pg.log | exit 1, 1 failed from the same wrong root output expectation. **Not the valid I1 RED.** |
| same pure selection after fixture correction, before production fix | task3-fix1-red-unit-valid-fixture.log | exit 1, 1 failed / 1 passed: stale str chain incorrectly had no issue; compatible list counterpart already passed and was retained |
| same PG selection after fixture correction, before production fix | task3-fix1-red-pg-valid-fixture.log | exit 1, 1 failed: API returned **200 instead of 422** |
| `uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py --tb=short -q` | task3-fix1-green-unit.log | exit 0, 42 passed |
| `uv run pytest -m integration tests/integration/workflow/test_p4_save_contract.py --tb=short -q` | task3-fix1-green-pg.log | exit 0, 16 passed; includes real save/delete/cross-save/startup/snapshot coordination |
| `uv run pytest -m integration tests/integration/workflow/test_workflow_reference.py tests/integration/workflow/test_p4_reference_migration.py --tb=short -q` | task3-fix1-reference-pg.log | exit 0, 8 passed, existing migration fixture restores incoming head |
| `uv run pytest -m unit --tb=short -q` | task3-fix1-full-unit.log | exit 0, **2788 passed, 352 deselected**, 54.94s; no warning summary in this non-coverage run |
| `make lint` / `make typecheck` | task3-fix1-lint.log / task3-fix1-typecheck.log | both exit 0; lint passed, pyright 0 errors/warnings/informations |
| `uv run ruff format --check` on the four changed Python files / `git diff --check` | task3-fix1-format.log / tool result | exit 0, four files formatted; diff clean |
| `COVERAGE_FILE=<evidence>/.coverage.task3.fix1 uv run pytest -m unit tests/unit/workflow/test_subworkflow_validation.py --cov=app --cov-report= --tb=short -q`, then `coverage json` | task3-fix1-coverage.log / task3-fix1-coverage.json / task3-fix1-changed-coverage.log | exit 0, 42 passed; **8/8 changed production executable lines covered** relative to da66132 |

Final checks above cover this fix snapshot. The original full workflow integration 292 and 96.80% changed-line coverage remain evidence for the previous snapshot, not new totals for this fix. Review request is limited to I1 and its directly affected tests. Existing baseline resource-warning disposition and Task4 runtime pin-output handoff remain unchanged. Parent-owned untracked evidence archive is untouched and excluded from this commit.

## Parent archival note

The credential scan blocked initial archival: the failed sandbox connection traceback in task3-red-save.log contained the disposable test database password. Before any evidence commit, the parent mechanically replaced literal/URL-encoded password occurrences with `<redacted-test-db-password>` in archival copies, preserving line boundaries. redaction-manifest.json lists affected files. Raw affected scratch logs are restricted to owner read/write and excluded from commits; no database-environment.sh is archived. This corrects any earlier assertion that every raw failure log was already credential-free.
