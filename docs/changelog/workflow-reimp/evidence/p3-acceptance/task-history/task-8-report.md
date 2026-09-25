# Task 8 report — TC-P3-09

Status: DONE, locally verified; independent review and whole-P3 acceptance remain controller-owned.
Base: `fcdf21f`, branch `workflow-reimp`. Local commit recorded below.

## Delivered files

- `app/services/workflow/run_retention.py`: explicit host-private cleanup, approved signature, root-tree count, transactional run deletion with node FK cascade, no scheduler/startup path.
- `app/core/config.py`: positive integer `WORKFLOW_DEBUG_RUN_TTL`, default 7 days; invalid configuration fails loading; preserved `WORKFLOW_RUNS_SUNSET_AT`.
- `docs/changelog/workflow-reimp/p3-debug-retention.md` and README link: operator-supplied approved URL/cutoff, same-predicate root ID/count preview and manual SQL, default ROLLBACK demonstration, timezone and maintenance preconditions.
- `tests/unit/workflow/test_run_retention.py` and `tests/integration/workflow/test_p3_retention.py`.

## Transaction / concurrency semantics

Controller explicitly approved this boundary before implementation: fresh PostgreSQL READ COMMITTED Session, SHARE ROW EXCLUSIVE before eligibility, quiesced/drained audit producers and no later backfill of deleted IDs. No recorder/schema/port changes.

Cutoff = aware now normalized to UTC minus positive ttl. Root predicate: mode=debug AND created_at < cutoff AND parent_run_id IS NULL AND (root_run_id=run_id OR root_run_id IS NULL). Canonical and legacy NULL roots qualify; orphan children do not. Recursive closure follows either root_run_id or parent_run_id, UNION deduplicates cycles and tolerates partial/malformed ancestry. Every member must be mode=debug and status success/failed. Running or unrecognized status and every non-debug descendant block the whole tree. Descendant age does not independently limit deletion. Exact cutoff equality survives. Returns roots, not deleted run-row count.

The workflow_runs table lock serializes INSERT/UPDATE/DELETE, including phantom children without ancestry FKs, until commit. Eligibility is evaluated after lock acquisition at READ COMMITTED, observing writers that committed during the lock wait. Existing Session transaction, non-PG backend, naive now and repeatable-read isolation are rejected. DELETE and FK node cascade occur in the same transaction; database exceptions roll back, emit structured exception logging, and propagate.

Tests hold a real writer transaction, observe an actual ungranted ShareRowExclusiveLock via pg_locks, then commit a release-child INSERT or running-child UPDATE: cleanup returns zero. Another real connection attempts child INSERT with lock_timeout while cleanup holds its lock: PostgreSQL raises lock timeout. No skipped or mocked concurrency assertions. Error injection executes actual division-by-zero after DELETE, proving run and node rows are restored by rollback.

Plain root/parent strings cannot prevent arbitrary late INSERTs AFTER cleanup commits. Operators must quiesce/drain audit producers and retries, and never resume/replay/backfill deleted IDs. Completed-root lifecycle helps but is not an absolute database guarantee. Table locking blocks ALL run writes and may be costly on large audit tables; no batching or performance claim. No ancestor-existence checks were added; recorder best-effort partial audits remain unchanged.

The documented SQL is actually executed in the guarded PG test, including BEGIN READ COMMITTED, lock, temporary eligibility result, root IDs/count preview, DELETE and ROLLBACK. Approved COMMIT variant changes only the final command. It passes the same complete retention matrix as the helper. Separate default-ROLLBACK demonstration preserves root, child and node rows.

## Exact TDD / gate evidence

Every test/gate sourced `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh` first (APP_ENV=test, tracing off, UV offline/no-sync, owned PG target). All logs below are alongside this report. RED deferred module imports so missing functionality failed collected test cases; after GREEN imports were normalized to ordinary top-level imports.

| Stage | Command after sourcing test-env.sh | Actual exit | Result / log |
|---|---|---:|---|
| RED unit | `uv run pytest -m unit tests/unit/workflow/test_run_retention.py -q` | 1 | 13 failed: missing setting, invalid TTL not rejected, absent cleanup module; `task-8-red-unit.log` |
| RED PG | `uv run pytest -m integration tests/integration/workflow/test_p3_retention.py -q` | 1 | 7 failed due to absent cleanup module; `task-8-red-pg.log` |
| GREEN unit final | `uv run pytest -m unit tests/unit/workflow/test_run_retention.py -q` | 0 | 13 passed in 0.98s; `task-8-green-unit.log` |
| GREEN PG final | `uv run pytest -m integration tests/integration/workflow/test_p3_retention.py -q` | 0 | 9 passed in 0.81s; `task-8-green-pg.log` |
| Full unit | `uv run pytest -m unit` | 0 | 2715 passed, 283 deselected in 52.20s; `task-8-full-unit.log` |
| Lint final | `make lint` | 0 | All checks passed; `task-8-lint.log` |
| Typecheck | `make typecheck` | 0 | 0 errors, 0 warnings, 0 informations; `task-8-typecheck.log` |
| Diff hygiene | `git diff --check` | 0 | no output |

For log redirection, the command was followed immediately by `result=$?`, then display and `exit $result`. Reported exits are actual exec completion values, not tail/cat statuses. Initial PG GREEN was 7 passed; final 9 includes executable SQL and stronger pg_locks observation. No failed GREEN test runs.

All PG commands used formal escalation. Existing pg_engine fixture checks exact backend/host/port/database/user before connecting, and live SELECT current_database()/current_user before destructive fixture setup. Passing fixture identity is `workflow_fix01_test` / `workflow_test`; redacted URL: `postgresql+psycopg2://workflow_test:[REDACTED]@127.0.0.1:15449/workflow_fix01_test`. No ambient deployment DB touched, migration, test resource teardown, push or merge.

Full-unit/typecheck production code stayed unchanged afterward. Later test-only refinements normalized imports/types and executed exact manual BEGIN/ROLLBACK; final focused tests and lint cover them. Controller owns broad final integration/coverage, not run here.

## Self-review / concerns

Read changed production, config diff, tests and operations docs. Checked TTL/default, terminal allowlist, strict boundary, partial ancestry, finite recursion, real phantom-write protection, rollback/FK cascade and truthful post-commit limit. SQL evidence exercises behavior rather than source-string matching. No scheduler or release-retention change. No remaining implementation doubt; mandatory operational limitations above and independent review remain.

A report-generation-only attempt used system python3 (3.9) and failed importing datetime.UTC before writing; rewritten as plain text. This did not affect source, tests or task gates.

## Log timestamps (UTC final file write)

- `task-8-red-unit.log`: 2026-09-25T13:14:47.988512+00:00
- `task-8-red-pg.log`: 2026-09-25T13:15:47.550752+00:00
- `task-8-green-unit.log`: 2026-09-25T13:20:16.097368+00:00
- `task-8-green-pg.log`: 2026-09-25T13:21:21.643904+00:00
- `task-8-full-unit.log`: 2026-09-25T13:20:29.078692+00:00
- `task-8-lint.log`: 2026-09-25T13:21:20.594118+00:00
- `task-8-typecheck.log`: 2026-09-25T13:19:41.661661+00:00

Local commit: `979a447` — `feat(workflow): support debug audit retention` (exit 0; six authorized files). Report/logs stay in ignored controller evidence workspace for later acceptance archival.


# Fix round 1 — accepted P1 cross-root partial deletion

Base `979a447`. Read complete `task-8-review.md` and `task-8-review-probe.log`, confirmed the counterexample, and obtained controller approval for the conservative closure rule before fixing. Prior initial self-review missed this malformed cross-root ownership edge case; this section supersedes the original no-doubt claim for that base.

## Root cause and exact fix predicate

The previous downward closure could contain a shared descendant C under A while C.parent_run_id pointed to retained B; unioning eligible tree member IDs then partially deleted B. Quiescence cannot fix stored contradictory ancestry.

Keep the existing cycle-safe downward closure S(A). After terminal/debug eligibility, require: for every member m in S(A), every **existing** run row referenced by m.root_run_id or m.parent_run_id must also be in S(A). An external existing ancestor rejects the ENTIRE candidate, not just its shared rows. Downward closure plus this outward-edge guard means selected members cannot have an ancestry edge crossing into retained existing rows. Shared A/B roots are therefore both retained even if both otherwise qualify, until their ancestry is repaired. Missing ancestor IDs remain tolerated; links within the closure and internal cycles remain valid. This does not add automatic data repair.

Changed only `app/services/workflow/run_retention.py`, `docs/changelog/workflow-reimp/p3-debug-retention.md` and `tests/integration/workflow/test_p3_retention.py`. Helper and exact executed manual SQL use identical new eligibility CTE. Existing config/unit guard code, locks, transactions, rollback, node cascade, missing-root tolerance, recorder, schema and public ports stay unchanged.

Regression matrix: running/release/fresh/otherwise-eligible conflicting roots × both root/parent field directions × direct/deep external ancestry × helper/manual SQL = 32 cases. Asserts zero root deletion and literal complete run/node sets retained. Two additional helper/manual cases prove a clean expired tree with absent ancestor IDs and an internal parent cycle is still deleted in full. Existing 9 matrix/rollback/concurrency cases also run.

## Fix TDD and exact gates

All commands source `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh`. PG executions formally escalated and retain the same exact URL/live identity guard for owned `127.0.0.1:15449/workflow_fix01_test`, user `workflow_test`; no other database, teardown, migration, push or merge.

| Stage | Command after environment sourcing | Actual exit | Output and retained log |
|---|---|---:|---|
| Regression RED | `uv run pytest -m integration tests/integration/workflow/test_p3_retention.py -q` | 1 | 32 failed, 11 passed in 2.01s; old predicate returned 1 or 2 instead of 0; `task-8-fix1-red-pg.log` |
| Intermediate post-fix run | same PG command | 1 | 32 failed, 11 passed in 3.13s; cleanup returned 0 correctly, but later fixture expectation used detached expired ORM objects; `task-8-fix1-green-pg.log` |
| Final GREEN PG | same PG command | 0 | 43 passed in 1.73s; `task-8-fix1-final-pg.log` |
| Focused unit | `uv run pytest -m unit tests/unit/workflow/test_run_retention.py -q` | 0 | 13 passed in 1.36s; `task-8-fix1-green-unit.log` |
| Full unit | `uv run pytest -m unit` | 0 | 2715 passed, 317 deselected in 52.36s; `task-8-fix1-full-unit.log` |
| Lint | `make lint` | 0 | All checks passed; `task-8-fix1-lint.log` |
| Typecheck | `make typecheck` | 0 | 0 errors, 0 warnings, 0 informations; `task-8-fix1-typecheck.log` |
| Diff hygiene | `git diff --check` | 0 | no output |

Intermediate failure diagnosis: seed commits expire ORM attributes and closes their Session. The new test computed expected run IDs afterward, raising DetachedInstanceError only once corrected deletion reached that assertion. Fixed the test expectation to independently specified literal IDs, retaining the production predicate unchanged. Regression RED was a real unsafe-deletion assertion failure, not this fixture problem. Logs retain both failures; no omitted failures or skipped concurrency assertions. Captured every command's `$?` immediately before tail/cat and exited with that captured code.

Self-review read the complete scoped diff, checked both SQL predicates, conservative whole-tree behavior, actual retained nodes, partial-audit tolerance and finite cycles. Clarified docs that no ancestor-existence gate is added to recorder writes; maintenance eligibility does inspect existing ancestry. Final code has no remaining known issue; independent scoped review is controller-owned. Whole-P3 acceptance still not claimed.

## Fix log timestamps (UTC)
- `task-8-fix1-red-pg.log`: 2026-09-25T13:34:05.840425+00:00
- `task-8-fix1-green-pg.log`: 2026-09-25T13:35:09.189280+00:00
- `task-8-fix1-final-pg.log`: 2026-09-25T13:36:16.114642+00:00
- `task-8-fix1-green-unit.log`: 2026-09-25T13:35:36.146357+00:00
- `task-8-fix1-full-unit.log`: 2026-09-25T13:36:27.144789+00:00
- `task-8-fix1-lint.log`: 2026-09-25T13:35:34.085495+00:00
- `task-8-fix1-typecheck.log`: 2026-09-25T13:35:39.372379+00:00

Fix commit: `83c2c56` — `fix(workflow): preserve cross-linked audit trees during retention` (actual exit 0). Post-commit working tree clean. Final repeated lint after literal expectation/doc clarification also exited 0; no production changes after tested SQL.
