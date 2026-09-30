# Task 7 implementation report — P6-01B live task canvas

**Status:** DONE. Commit `3a60e995f99eb32405cddb3e06b353b99495e28b` (`feat(web): display live workflow task runs`). Working tree clean after the scoped commit. No push, merge, deployment, backend edit, real network, or LLM call.

## Delivered

- Added `streamTask(id, inputs, onFrame, signal?)` for the authorized `/workflows/{id}/tasks/stream` route and `fetchTaskStreamUpdates(id, taskId, cursor)` for `/tasks/updates`. The optional fourth `AbortSignal` is a frontend helper extension for lifecycle cancellation; the frozen three-argument call remains valid and backend contracts are unchanged. Both use the shared SSE/request utilities. The shared SSE connector now preserves a prestream 422 JSON envelope as `error.response`, allowing the existing field issue mapper to show `metadata.issues`; existing 401 refresh and generic error behavior remains covered.
- The v2 execute form launches one task stream, consumes sequenced frames through Task 6's `createContiguousTaskCursor`, polls only the authorized updates route for gaps or interrupted delivery, and never reruns the business task to recover transport. It buffers `task_result` until a contiguous successful `done` before showing full business outputs. Pending/incomplete/expired replay displays an authorized audit path without claiming an unknown result. Initial `task_init` preserves selected root run ID and workflow version; child `run_started` frames do not replace either half of that root identity.
- `projectLiveInstance` places each node at its stable `node.key` while runtime instances use `run_id:execution_id`. The dialog reducer preserves repeated/parallel activations, loop index, child/grandchild run ancestry, parent canvas location, `sub_run_id`, status, duration, and sanitized node outputs/errors as delivered by the backend. The live overlay renders process details as Vue text; the existing completed audit projection still uses persistent row IDs and remains independently readable. Final task outputs are rendered from `task_result`, never from truncated audit rows.
- Each close, unmount, run start, and workflow route change cancels delivery and advances a generation so stale SSE and awaited poll callbacks cannot mutate replacement state, including same-workflow and A→B→A navigation. A new root also clears the previous completed overlay before the new run finishes.
- For refresh/reopen, session storage holds metadata only: task ID, exact root run ID, workflow ID/version, and owner ID. The dialog replays from cursor **0** through the authorized updates endpoint before showing process or business output, so it never restores an advanced cursor with absent display state. It rejects a changed owner or mismatched root pair. If the short replay buffer expired, the exact saved root is shown only after an authorized run-tree read succeeds; denied or unavailable audit shows no cached content. A page refresh requires reopening the task dialog to view recovery. No node/process/business output is persisted locally.
- Retained the v2 load/save, publish, input field issue, and completed audit paths. No new product semantics or backend changes.

## TDD and verification evidence

All raw logs below are retained beside this report. Exit codes are from the original commands, not inferred from truncated tails.

| Phase | Command / log | Exit and result |
|---|---|---|
| RED | `cd agent-web && npm test -- tests/workflow/v2-task-stream.spec.ts tests/workflow/v2-run-overlay.spec.ts` — `p6-task7-red.log` | **1**, three expected live-stream failures; audit overlay tests already passed. |
| RED | `npm test -- tests/utils/sse.spec.ts` — `p6-task7-sse-red.log` | **1**, 422 field envelope lost by SSE connector. |
| RED | `npm test -- tests/workflow/v2-task-stream.spec.ts` — `p6-task7-restore-red.log` | **1**, no authorized cursor-zero restoration. |
| RED | `npm test -- tests/workflow/v2-task-stream.spec.ts` — `p6-task7-done-red.log` | **1**, result appeared before contiguous done. |
| RED | `npm test -- tests/views/workflow-cross-path.spec.ts` — `p6-task7-old-run-red.log` | **1**, second run still displayed prior root overlay. |
| GREEN | Focused API/SSE/live/dialog/cross-path suite — `p6-task7-focused-final.log`; old-root fix — `p6-task7-old-run-green.log` | **0**, 46/46 focused tests; old-root cross-path 1/1. |
| GREEN | `cd agent-web && npm test -- --maxWorkers=2` — `p6-task7-frontend-full-final2.log` | **0**, 89 files, **897/897 tests**. |
| GREEN | `cd agent-web && npm run type-check` — `p6-task7-type-final3.log` | **0**. |
| GREEN | `cd agent-web && npm run build` — `p6-task7-build-final3.log` | **0**. |
| GREEN | `env APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache uv run pytest -m unit` — `p6-task7-backend-unit.log` | **0**, **3151 passed**, 409 deselected. |
| GREEN | Same explicit environment with `make lint` — `p6-task7-backend-lint.log` | **0**, all checks passed. |
| GREEN | Same explicit environment with `make typecheck` — `p6-task7-backend-typecheck.log` | **0**, pyright 0 errors/warnings. |

Before backend gates, the tokenizer cache directory was confirmed present/readable and contained two cache files. Heavy frontend and backend suites ran sequentially. No local PostgreSQL integration was needed for this frontend-only task. `git diff --cached --check` was clean; staged file list contained only the 12 Task 7 source/test files before commit.

The full frontend run retains existing `--localstorage-file` warnings and Vue Flow test-container style/size warnings. The build retains the existing >500 kB chunk warning. These are warnings, not failed checks; no new runtime warning was observed in the focused tests.

## Files and interface handoff

Committed source: `agent-web/src/api/workflow.ts`, `src/utils/sse.ts`, `src/workflow/v2RunOverlay.ts`, `src/views/workflow/WorkflowExecuteDialog.vue`, `WorkflowActionsV2.vue`, `WorkflowDesignerView.vue`, and `canvas/WorkflowRunOverlay.vue`. Committed tests: `agent-web/tests/workflow/v2-task-stream.spec.ts`, `workflow-execute-v2.spec.ts`, `views/workflow-cross-path.spec.ts`, `api/workflow.spec.ts`, and `utils/sse.spec.ts`.

The controller may review `projectLiveInstance(event)` and `streamTask(id, inputs, onFrame, signal?)`, plus the dialog's private replay/lifecycle policy. The `live` event passes `{instances, runId, workflowVersion, active}` to the designer; `executed` remains the full `WorkflowTaskResult` event and fires only after a successful contiguous `done`. Completed audit uses `projectAuditInstances` unchanged.

## Self-review and concerns

I inspected the staged diff, all scoped file names, and the live/audit separation. The stale prior-run overlay found during self-review was reproduced RED and fixed before commit. Remaining limitation: process replay is bounded by the server's short retention; after expiry, the UI offers only the authorized audit tree and cannot reconstruct lost process frames or infer full task outputs. The backend same-session checkpoint overlap issue is assigned to Task 8 and was not changed here.

## Review fix round 1 — I1–I3 (supersedes earlier result timing)

**Status:** DONE. Commit `4d9de16c623ca34c17e2b4941f8df76200348464` (`fix(web): retain task results and reset execution guards`). Working tree clean. Reviewed `task-7-review.md` in full; changed only its three accepted findings.

- **I1:** A contiguous `task_result` now immediately sets the full business result and emits `executed` once. This event means the authoritative business payload is available; it does **not** mean `done` was received. A separate delivery state remains `pending` until a contiguous `done` arrives. If replay becomes incomplete first, the result stays visible with an explicit unconfirmed-delivery indicator and authorized audit link. The former report statement that `executed` waits for `done` is superseded by this paragraph. The result is still never inferred from EOF or `run_finished`.
- **I2:** Restored `nodeJsonInvalid` to the `WorkflowActionsV2` blocked expression. The malformed node draft test now proves publish and task buttons are disabled, neither API is called, and the original invalid text remains editable.
- **I3:** A new execution and prop close/reopen both reset `treeLoading`. The old audit request's `finally` remains generation guarded, so it cannot clear a newer audit request's busy state. Tests cover deferred old audit followed by a new task and close/reopen with overlapping audit requests.

**TDD:** `cd agent-web && npm test -- tests/workflow/v2-task-stream.spec.ts tests/views/workflow-designer-v2.spec.ts tests/workflow-execute-v2.spec.ts` exited **1** in `p6-task7-fix1-red.log`: five expected failures across I1–I3 (the audit test is parameterized). After minimal fixes, the same command exited **0**, 58/58 tests, in `p6-task7-fix1-green1.log`.

**Required gates, all distinct raw logs beside this report:** `npm test -- --maxWorkers=2` exited **0**, 89 files and **898/898** tests (`p6-task7-fix1-frontend-full.log`); `npm run type-check` exited **0** (`p6-task7-fix1-type.log`); `npm run build` exited **0** (`p6-task7-fix1-build.log`). The tokenizer cache was verified present/readable before backend gates. With explicit `APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 UV_CACHE_DIR=/private/tmp/p6-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache`, `uv run pytest -m unit` exited **0**, **3151 passed/409 deselected** (`p6-task7-fix1-backend-unit.log`); `make lint` exited **0** (`p6-task7-fix1-backend-lint.log`); `make typecheck` exited **0**, 0 errors/warnings (`p6-task7-fix1-backend-typecheck.log`). Heavy suites ran sequentially. `git diff --cached --check` was clean and the index contained only the five owned fix files before commit.

**Warning baseline:** The final frontend log retains `--localstorage-file` warnings (for example line 38), Vue Flow test-container size/style warnings (lines 62–63), and unresolved `el-pagination` stub warnings (lines 102/115). The bounded pre-task baseline has the same categories at lines 8, 41–42, and 57/70 respectively. The build has the existing >500 kB chunk warning (fix log line 76). These warnings are recorded separately from passing gates and were not changed in this scoped fix.

**Self-review:** The corrected result policy preserves full outputs on partial delivery while the status copy avoids claiming a received `done`. The audit flag resets at both generation replacement paths. No backend or unrelated file changed. Remaining bounded-replay limitation and Task 8 same-session checkpoint issue are unchanged.
