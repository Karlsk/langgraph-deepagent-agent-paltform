# Task 6 implementation report

## Scope and implementation

- PUT now always stores a fresh `status=draft` version before rendering body/hash; client published status and repeated identical payloads cannot bypass drafting.
- Added private `_PublishResult` / `_publish_definition_committed(session, workflow_id, comment)`. The existing shared per-ID lock and dependency transaction lock cover authoritative current-definition selection, pure `Phase.publish` validation, max+1 allocation, three-table update, immutable snapshot insertion with comment, reference projection, and exactly one write commit. Public store signatures are unchanged, and the independently committing snapshot helper is never called.
- Repeating publication on the still-current published definition validates its immutable snapshot and returns its exact version/created_at without commit, current-row/snapshot/reference/registry/mirror writes or comment changes.
- Reuses Task 5's pure publish gate and DB-selected dependency closure; published pins remain valid after a child's subsequent draft PUT. Historical snapshot reads explicitly require status and identity alongside hash/model validation. A corrupt published current snapshot fails closed rather than becoming a no_change success.
- Added admin-only `POST /workflows/{id}/publish`, optional comment validation, safe gate issue envelopes, and best-effort post-commit registry/mirror handling.
- Added authenticated `GET /workflows/{id}/versions` with dedicated rate limit, locked descending immutable snapshot pagination, page/pageSize defaults and bounds, five frozen item fields and PageResult envelope. Retained history remains listable after deletion. No YAML reads.
- Extended the guarded PostgreSQL suite with both PUT/publish ordering cases, late commit rollback, and exact repeated-publication timestamp/no-write checks.

## TDD evidence

All Python commands used:

```text
APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1
UV_CACHE_DIR=/private/tmp/p5-uv-cache
TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache
```

RED command: `uv run pytest -q tests/unit/workflow/test_api_publish.py tests/unit/workflow/test_api_versions.py`

Result: **17 failed in 2.46s**. Publish/versions returned 404 because their routes were absent; PUT preserved client published status. These were expected behavior failures. Evidence: `/private/tmp/p5-t6-red.log`.

GREEN same command: **17 passed in 2.05s**. Evidence: `/private/tmp/p5-t6-green.log`.

Self-review added task/chat incomplete-output HTTP gate coverage and an observed single-commit assertion that verifies three-table truth equals the published immutable snapshot inside that commit. Final focused command additionally used `--cov=app.workflow.store --cov=app.workflow.api --cov-report=json:/private/tmp/p5-t6-coverage.json`.

Result: **20 passed in 3.90s**. Evidence: `/private/tmp/p5-t6-focused.log`. New-function executed statement coverage: `_publish_definition_committed` 41/41, `publish_workflow` 28/28, `_query_workflow_versions` 12/12, `list_workflow_versions` 9/9 (100%).

## Project gates

- Initial full unit gate: **2973 passed, 383 deselected in 61.12s** (`/private/tmp/p5-t6-unit.log`).
- Final full unit gate: **2976 passed, 383 deselected in 59.47s** (`/private/tmp/p5-t6-unit-final.log`).
- `make lint`: **All checks passed** (`/private/tmp/p5-t6-lint-final.log`).
- `make typecheck`: final **0 errors, 0 warnings, 0 informations** (`/private/tmp/p5-t6-types-final.log`).
- `git diff --check`: clean.

## PostgreSQL integration verification

Command: `WORKFLOW_TEST_DATABASE_URL=postgresql://workflow_test@127.0.0.1:15449/workflow_fix01_test uv run pytest -q tests/integration/workflow/test_version_pinning.py` with the offline environment above.

The existing fixture validates the exact requested URL, then live database and user identity before any cleanup/write. The sandbox initially refused localhost sockets (`Operation not permitted`). The exact same command was retried with approved escalation; the specified endpoint returned **Connection refused**. All **14 cases errored during fixture setup**, before live identity verification or database writes. Evidence: `/private/tmp/p5-t6-integration.log`. No other database was attempted. This initial environment blocker was subsequently resolved as follows.

The controller then provisioned a new dedicated disposable container `codex-workflow-p5-db`, bound only to `127.0.0.1:15449`, and supplied its local test credentials (omitted here). Before migrations, verified settings URL tuple and live `SELECT current_database(), current_user` = `workflow_fix01_test` / `workflow_test`. Ran Alembic upgrade to head only on that verified empty database. The same guarded integration test command, with the authorized `postgresql+psycopg2` URL, then passed: **14 passed in 1.49s** (`/private/tmp/p5-t6-integration-final.log`). Both write orderings and rollback/no-write cases are now verified against PostgreSQL. No other database/container was used.

## Files

- `app/workflow/store.py`
- `app/workflow/api.py`
- `app/core/config.py`
- `tests/unit/workflow/test_api_publish.py`
- `tests/unit/workflow/test_api_versions.py`
- `tests/integration/workflow/test_version_pinning.py`
- This local implementation report (not part of code commit).

## Self-review and concerns

- No public store signature, model schema, migration, App pin implementation, Task 5 pure gate, or unrelated feature changed.
- No real LLM/network calls in unit tests. Integration attempted only the explicitly authorized local disposable PostgreSQL fixture.
- Existing FastAPI/slowapi forward-reference behavior prevents a module-local DTO union annotation on this decorated route. Used the established sync-route pattern: `Any` body followed by explicit Pydantic DTO validation, preserving safe structured errors and strict extra/comment validation.
- Existing raw test-app unauthenticated dependency returns 403; tests assert authentication is enforced. Host application retains its configured auth exception handling.
- API/store were already large; changes remain in the explicitly planned files rather than introducing an unplanned service/module split.
- No remaining verification blockers; isolated PostgreSQL coverage now passes. Container cleanup is owned by the controller after final P5 acceptance.

## Commit

`220e957 feat(workflow): publish atomic workflow snapshots`

Six authorized code/test files committed; local task report is intentionally untracked/ignored by the existing task-report convention. Working tree clean after commit.

## Review follow-up: existing-reference rollback regression

Review identified one minor evidence gap: the original late-commit rollback case used a reference-free leaf. Added only `test_failed_parent_publish_restores_existing_pinned_reference_rows` and the reference-model import in `tests/integration/workflow/test_version_pinning.py`; no production behavior changed.

The new PostgreSQL case publishes a child, saves a parent pinned to that child, and records the full original reference rows (including their IDs), current definition, all version snapshot columns, and parent mirror bytes. Its injected commit failure first proves that the pending parent is version 2/published, the immutable pending snapshot equals that definition, and the reference row has actually been replaced (different sequence ID). It then raises; the test asserts exact equality of all original reference rows, current version/definition, snapshots, and mirror bytes after rollback. This prevents an early validation rejection or an untouched projection from making the test pass vacuously.

Validation used the same supplied offline environment and only the guarded dedicated disposable database `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`. Existing `pg_engine` verified endpoint tuple and live database/user identity before cleanup; local test credentials remain omitted here.

- `uv run pytest -q tests/integration/workflow/test_version_pinning.py` with authorized `WORKFLOW_TEST_DATABASE_URL`: **15 passed in 1.63s** (`/private/tmp/p5-t6-review-integration.log`).
- `uv run pytest -m unit -q tests/unit/workflow/test_api_publish.py tests/unit/workflow/test_api_versions.py`: **20 passed in 3.31s** (`/private/tmp/p5-t6-review-unit.log`).
- `make lint`: **All checks passed** (`/private/tmp/p5-t6-review-lint.log`).
- `make typecheck`: **0 errors, 0 warnings, 0 informations** (`/private/tmp/p5-t6-review-types.log`).
- `git diff --check`: clean.

This was a test-only precision improvement with no discovered defect, so no artificial RED or production fix was introduced. The previously recorded **2976 passing full unit tests** remain the production gate; only the directly related unit suite was repeated for this integration-only follow-up. No remaining concern.

Follow-up commit: `e1a8986 test(workflow): verify pinned references survive failed publish`. One test file changed; working tree clean after commit.
