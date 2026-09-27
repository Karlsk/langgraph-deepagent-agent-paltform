# Task 9 — P5 cross-path regression implementation report

## Scope and implementation

Base: `a98a148`, current branch, no worktree. New tests and migrations only; no production code changes.

- New `test_task_no_memory.py`: repeated host/registry execution through deterministic Python node observes actual pre-execute VarPool, checks no prior node/output value, independent run IDs and detached returned values; real PostgreSQL recorder status/version/output checked. Two invalid output variants check failed draft-version audit after a prior publication.
- `test_version_pinning.py`: audited historical root snapshot is parsed and replayed on a cold registry after PUT/publish changes current output. Stored old/replay snapshot equality, output, and versions checked.
- `test_chat_flow.py`: real SQLite store, App publish, runtime cache, pinned bridge and graph check old App, separately new App and republished App. Old runtime retains memory policy despite ORM mutation. Six success audits retain exact pins/output. Invalid whitespace/non-string Answer audits remain failed on published pin while newer repaired draft exists.
- Durable `docs/changelog/workflow-reimp/p5-progress.md` records implementation references, regression evidence, legacy migration authorization, final gates and formal acceptance boundary. No Spec-P5 DoD/README completion claims.

## Authorized legacy-test scope extension

Full integration first exposed 15 failures and 16 setup errors, documented in `task-9-integration-failures.md`. Controller explicitly authorized only six legacy files before edits:

1. `test_history_reset.py`: module-local wrapper of existing guarded fixture upgrades v8 to w9 for current AgentApp model and restores incoming v8 in finally. Existing endpoint and live DB identity guard executes before mutation. Shared timestamp-migration fixture and Task 7 pin fixture unchanged.
2. `test_p3_chat_audit.py`: real published child/root snapshots and explicit matching App/graph pin, query-only audit, explicit full-history input to deterministic reply; retained nested lineage/session/trace assertions and invoke/stream coverage.
3. `test_p3_langfuse_offline.py`: same published pin migration, terminal Answer projection from child result. Real SDK/offline exporter/fake LLM, span ancestry, ownership, token and invoke/stream assertions preserved.
4. `test_save_workflow.py`: direct task body, new response contract, exact deprecation header; fixture installs same middleware already installed in production.
5. `test_store_roundtrip.py`: legal LLM Answer marker instead of HTTP; backfill YAML also gains legal marker. Roundtrip/table/version/unique/backfill assertions preserved.
6. `test_sync_api.py`: empty-shape chat fixture uses an LLM Answer outlet. Original empty-value/sync assertions remain.

No tests removed, skipped, weakened to arbitrary errors, or production defects concealed.

## Environment and database safety

All tests use `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p5-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache`.
`WORKFLOW_TEST_DATABASE_URL` is the separately provided credential-bearing environment variable; not reproduced in documentation. Guard requires PostgreSQL at `127.0.0.1:15449/workflow_fix01_test`, user `workflow_test`, and verifies `current_database()` / `current_user` before destructive fixtures. Only the authorized disposable DB is used. First sandboxed run could not connect; approved local-network execution resolved this, with no production change.

Post-full-suite read-only guard verified live DB/user and **revision v8d4b0f5c3e2**, restored to entry revision. No worktree/push/merge/deploy/subagents, external real network or real LLM calls. SDK tests use offline exporter and forbid Python socket connections; database transport is the permitted local integration dependency.

## TDD / regression evidence

- New scoped test command: `uv run pytest -q tests/integration/workflow/test_task_no_memory.py tests/integration/workflow/test_version_pinning.py tests/integration/agents/test_chat_flow.py` → **25 passed, 3.64s** (`/private/tmp/p5-task9-focused.log`). Initial sandbox connection errors are environment setup failures, not RED.
- These tests passed against completed Tasks 1–8. This is honest regression coverage; no fabricated RED or unnecessary implementation edit.
- First full integration command → **338 passed, 15 failed, 16 errors**, 79.02s (`/private/tmp/p5-task9-integration.log`). Exact failures/causes in `task-9-integration-failures.md`.
- Authorized six-file focused command (`uv run pytest -q` plus the six files above) → **117 passed, 3 failed**, 62.61s (`/private/tmp/p5-task9-legacy-focused.log`). Residual failures were two backfill fixtures missing Answer and the test application's missing production deprecation middleware.
- Corrected four affected files including matching App pin: `uv run pytest -q tests/integration/workflow/test_p3_chat_audit.py tests/integration/workflow/test_p3_langfuse_offline.py tests/integration/workflow/test_save_workflow.py tests/integration/workflow/test_store_roundtrip.py` → **30 passed**, 28.11s (`/private/tmp/p5-task9-legacy-final.log`). History-reset and sync groups passed in the preceding six-file run.

## Final gates

- `uv run pytest -m unit` → **3008 passed, 396 deselected**, 60.49s; no warning summary (`/private/tmp/p5-task9-unit-final.log`).
- `uv run pytest -m integration tests/integration/workflow tests/integration/agents` → **369 passed**, 95.51s; no warning summary (`/private/tmp/p5-task9-integration-final.log`).
- `make lint` → **All checks passed** (`/private/tmp/p5-task9-lint.log`).
- `make typecheck` → **0 errors, 0 warnings, 0 informations** (`/private/tmp/p5-task9-typecheck.log`).
- `git diff --check` → clean.

## Coverage evidence and limits

Coverage command: `uv run pytest -m unit --cov=app/workflow --cov=app/services/agents --cov=app/models/agent_assets.py --cov-report=json:/private/tmp/p5-task9-coverage.json --cov-report=term` → **3008 passed**. Actual collected service/engine overall statement coverage 92%. Intersect added line numbers from `git diff 7cc9d63 --unified=0 -- app/workflow app/services/agents` with executed/missing line sets in coverage JSON: **528/535 = 98.69%** P5 changed executable statement coverage.

Per file covered/changed executable lines: agent_apps_service 23/27; chatflow_graph 33/35; runtime 17/17; workflow_bridge 29/29; api 107/107; graph_builder 48/48; outputs_contract 88/88; registry 11/11; store 58/58; topology 52/53; validation 62/62. Catalog adds no executable statement. Task 9 adds no production code.

The extra model source argument was not imported as a coverage module and emitted a coverage warning; no model lines are included in the 535 denominator. Model/migration behavior is covered by Task 7 independent evidence and the passing migration integrations. Coverage execution also emitted SQLite ResourceWarnings; allocation ownership was not established. Normal full unit reruns before and after final fixture edits had zero reported warnings. Do not call coverage output pristine.

## Self-review

Read all owned and authorized extension diffs. Actual production paths are exercised; probes only observe the node boundary, no fake registry result replaces execution. Replays use persisted audited content, Apps use pinned immutable definitions, audit rows are queried after completion. All imports remain at module level; no secret values committed. All new assertions passed. No unresolved correctness concern.

Formal Task 9 independent review, whole-change review and `rdp-verification` acceptance belong to the controller and remain pending. Actual external Langfuse-platform visibility remains outside this offline evidence.

## Commit

`6dfff1b test(workflow): cover P5 cross-path behavior`

Post-commit self-review: commit contains exactly ten owned/authorized test and progress files; no production file, spec completion or README modification. Working tree clean.
