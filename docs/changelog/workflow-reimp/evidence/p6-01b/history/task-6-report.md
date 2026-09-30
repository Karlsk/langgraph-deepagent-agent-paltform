# Task 6 — workflow chat process and contiguous recovery

Status: DONE_WITH_CONCERNS. Product scope is implemented and final gates pass. The concern is the excluded backend preflight network attempt and incomplete original failure log described below. Base commit was `156b74b` (accepted Task 5); controller owns independent review.

Scoped commit: `58ee96ff861242c9b7163aa64fa4ed4d1da8849c` — `feat(web): show workflow chat process and answer`. The staged index contained exactly the seven Task 6 source/test files; `git diff --cached --check` passed and the worktree is clean after commit. Report and logs were not committed.

## Implementation

- Expanded frontend `StreamEvent` and chat update/status types to the actual Task 5 frame projection, including process, Answer, identity, replay completeness, and run fields. Existing legacy optional fields remain.
- Added `src/utils/contiguousTaskCursor.ts` as a private, pure, task-local policy for both Task 6 chat and Task 7 canvas. API: `createContiguousTaskCursor(taskId, lastDisplayedSeq, display)` returns `accept(event)`, `lastDisplayedSeq`, `nextCursor`, `hasGap`. It accepts only matching `(task_id, seq)`, holds out-of-order frames, drains only consecutive frames, and deduplicates the same identity. Task 7 may import this utility without importing chat state.
- Chat reducer pairs node start/finish by `(run_id, execution_id)`, moves finished rows into actual finish order, and stores classification, status, duration, output/error, iteration and parent/sub-run context. Node output never enters assistant text. Answer deltas form one provisional reply; reset removes it; final replaces it; enhanced wrapper messages cannot duplicate it. Legacy message/tool/summary/interrupt/history paths remain.
- Persisted one task-local snapshot containing task ID, last contiguous displayed seq, displayed items, Answer mode, round boundary, run audit IDs and current auth user ID. `loadHistory()` first succeeds through the existing authorized session API, then checks owner ID before restoring local content. A fresh mount and same-view session switch are covered. A legacy bare task ID is resumed from replay cursor 0.
- Polling asks from `lastDisplayedSeq + 1`, never trusts server `next_cursor` as display coverage. Pending/unknown remains nonterminal; incomplete/expired replay retains an audit offer rather than guessing a result or resubmitting the prompt. The audit button calls the existing authenticated `getWorkflowRun` API and renders returned data as escaped text. The audit recovery identity survives refresh and remains owner-bound.
- `agent-web/src/api/chat.ts` required no code change: its existing `fetchTaskUpdates` return type now exposes the added fields through the updated shared type.

## TDD evidence

Valid RED before implementation: `task-6-red.log` had four expected workflow failures (process rows, gap recovery, restored display/cursor, incomplete audit). Additional valid RED logs: `task-6-ui-red.log`, `task-6-audit-red.log`, `task-6-owner-red.log` (after correcting a test-environment `localStorage` setup error), `task-6-session-red.log`, `task-6-reset-red.log`, `task-6-expired-red.log`, `task-6-audit-restore-red.log`, `task-6-continuation-red.log`, `task-6-legacy-red.log`, and `task-6-instance-red.log`. Each names the missing behavior; no source-string assertions. `task-6-focused.log` is final GREEN: 34/34 focused frontend tests.

## Final verification

- `task-6-frontend-test.log`: `npm test -- --maxWorkers=2` → **866 passed, 88 files**, exit 0. It prints 13 Node `--localstorage-file` warnings; this warning category is also present in the controller's bounded frontend baseline (12 occurrences). I do not claim pristine output.
- `task-6-type.log`: `npm run type-check` → exit 0.
- `task-6-build.log`: `npm run build` → exit 0. Vite prints nonblocking dynamic-import warnings for unchanged auth/router modules and a >500 kB chunk warning. Their baseline incidence was not independently established here.
- `task-6-backend-unit.log`: **3151 passed, 409 deselected**, exit 0. Exact successful offline invocation: `UV_CACHE_DIR=/private/tmp/p6-uv-cache TIKTOKEN_CACHE_DIR=/Users/gaorenjie/.cache/uv/archive-v0/GV5Rq18WZ6osBZFwmmdFl/llama_index/core/_static/tiktoken_cache APP_ENV=test LANGFUSE_TRACING_ENABLED=false UV_NO_SYNC=1 UV_OFFLINE=1 uv run pytest -m unit -q`. The tiktoken cache directory was checked readable. Task 7/8 should reuse this full environment to prevent collection network access.
- `task-6-lint.log`: `make lint` → Ruff all checks passed. `task-6-backend-type.log`: `make typecheck` → Pyright 0 errors/warnings/informations. `git diff --check` passed.

## Preflight incident and limits

The first backend command failed on sandbox access to the default UV cache before collection. A second command used a private UV cache but omitted the existing tiktoken cache path; collection attempted HTTPS, yielding 45 `requests.exceptions.ConnectionError` collection errors. Neither is valid offline RED or final acceptance. There was no real LLM invocation. The redirected failed log was overwritten during correction, so the original raw failure output cannot be supplied. `task-6-backend-preflight-incident.txt` explicitly records only surviving tool-output excerpts. The corrected final command above is the accepted backend gate.

Session snapshots are stored in `sessionStorage` and only shown after authorized history read plus matching stored user ID. If storage quota blocks a write, the older snapshot/cursor remains; replay begins from that earlier contiguous point. Audit read remains under the existing server authorization. The process UI uses Vue text interpolation, never raw HTML.

## Self-review and scope

Reviewed pairing with repeated node keys, final Answer replacement, approval continuation, deepagents regression tests, refresh/session switching, incomplete/expired recovery, owner isolation, and escaped node output. No backend product files, API route implementation, state framework, network/LLM test fixture, or unrelated frontend scope changed. Scoped source/test files are the chat composable, shared cursor utility, shared types, two chat views, and two frontend test files. Report/logs are intentionally outside the commit.

## Independent review fix round 1

The independent `task-6-review.md` found four Important issues (I1–I4), all fixed in the chat composable and tests. The original Task 6 commit remains the base for this scoped correction.

- **I1 stop/new round:** `runStream` invalidates and detaches the previous cursor/task before the new request can bind its `task_init`. It retains a known old root audit pair in the owner-bound recovery marker and removes an unconfirmed partial Answer, while `stop()` alone still preserves the task snapshot for a later authorized refresh. A stopped t1 followed by t2 now displays t2's final Answer and does not poll t1.
- **I2 stale asynchronous work:** a monotonic generation invalidates SSE callbacks/finalizers, poll responses/errors, and history/status continuations on stop, session change, and new round. Polling permits one updates request at a time. Tests settle an old poll after stop and replacement, reject one after stop and A→B→A, settle an old SSE after t2 starts, delay old A history across A→B→A, and hold a poll across multiple timer intervals.
- **I3 audit identity:** root workflow ID and root run ID update together only from `task_init` or a root run frame; child frames cannot replace the root workflow ID. A component test clicks the recovery action and verifies the authenticated `getWorkflowRun('root-workflow', 'root')` call after a child frame.
- **I4 authoritative history:** on expired/incomplete task status, the authorized L2 projection replaces the stale process/partial snapshot before recovery is shown. If polling later reports incomplete or fails, the reducer refreshes authorized history and falls back to the last successful authorized projection if that read fails. It never appends a second Answer from the snapshot. Tests cover both immediate expiration and pending→incomplete after refresh with a completed L2 reply.

TDD RED: `task-6-fix1-red.log` has four expected I1/I2/I3/I4 behavior failures before production edits. `task-6-fix1-recovery-red.log` then has the expected pending→incomplete history failure before the recovery refresh. Those runs are distinct from final gates. Final focused log `task-6-fix1-focused-final.log`: **53/53 passed**.

Final exact frontend snapshot: `task-6-fix1-frontend-full-final.log` → **876 passed across 88 files**; `task-6-fix1-type-final.log` and `task-6-fix1-build-final.log` → exit 0. Backend product files were unchanged; after the implementation and before the final test-only assertions, `task-6-fix1-backend-unit.log` → **3151 passed, 409 deselected**, `task-6-fix1-lint.log` → Ruff clean, and `task-6-fix1-backend-type.log` → Pyright 0 diagnostics. Those backend commands used every variable in `backend-offline-env.md`, including the exact tiktoken cache path verified readable before launch. No new external network or LLM test call occurred in this fix round.

Output is not claimed pristine. The full frontend log contains Node `--localstorage-file` warnings, a category established in `frontend-baseline-bounded.log`. The final build log has `@vueuse/core` annotation warnings, auth/router dynamic-import warnings, and a >500 kB chunk warning; all three categories are present in `docs/changelog/workflow-reimp/evidence/p6-01a/final-verification/build.log` (annotation lines 6–17, import lines 20/23, chunk line 75). The view test now stubs `ElDialog`, removing its own unresolved-component warnings from the focused run. No unrelated warning cleanup was made.

Fix-round source/test scope: `agent-web/src/composables/useChatStream.ts`, `agent-web/tests/composables/workflow-chat-stream.spec.ts`, and `agent-web/tests/components/chat-session-view.spec.ts`. Independent re-review is controller-owned.

Fix commit: `6941d393338e8f8023f09dca7f306873882183d5` — `fix(web): isolate workflow chat recovery across rounds`. The staged index contained exactly the three fix-round files, `git diff --cached --check` passed, and the worktree is clean after commit. The final full frontend log above covers this committed source/test snapshot.

## Independent re-review fix round 2

`task-6-rereview.md` accepted I1–I3 and found the remaining I4 alias/fallback error. The authorized L2 projection now has its own deep copied snapshot; no assignment shares its array or nested rows with the mutable live view. Immediate status recovery, later poll recovery, and fallback after a failed history read each assign a fresh copy. When replay has delivered an authoritative `answer_final`, recovery retains it. If current-turn L2 history already has a reply, the received final replaces that reply; if history lags, it adds one. Earlier turns with identical reply text remain intact.

TDD RED evidence is distinct and behavioral: `task-6-fix2-red.log` has three expected failures for retained provisional text after failed refresh, lost received final, and nested row alias. `task-6-fix2-same-text-red.log` catches suppression of a new final matching an earlier turn. `task-6-fix2-stale-reply-red.log` catches duplicate current-turn replies when L2 has older text. Final focused `task-6-fix2-focused-final.log`: **59/59 passed**.

Final frontend source/test snapshot: `task-6-fix2-frontend-full-final.log` → **882 passed, 88 files**, `task-6-fix2-type-final.log` → exit 0, `task-6-fix2-build-final.log` → exit 0. Required backend gates ran sequentially with the complete readable offline environment before the last frontend-only reconciliation edit: `task-6-fix2-backend-unit.log` → **3151 passed, 409 deselected**, `task-6-fix2-lint.log` → Ruff clean, and `task-6-fix2-backend-type.log` → Pyright 0 diagnostics. Backend source and tests did not change after those gates. No network or LLM test call occurred in this round.

Output is not pristine: final frontend tests still show the baseline Node `--localstorage-file` warning category; final build still shows baseline `@vueuse/core` annotations, auth/router dynamic import notices, and the large chunk notice. The matching categories and locations are documented above against the P6-01A build baseline and bounded frontend baseline. No unrelated tooling changes were made.

Fix-round2 scope is only `agent-web/src/composables/useChatStream.ts` and `agent-web/tests/composables/workflow-chat-stream.spec.ts`. The independent re-review remains controller-owned.

Fix-round2 commit: `c620a7c86367e7e6dc34dbc770a9b44001729df9` — `fix(web): preserve workflow answer through replay recovery`. The staged index contained exactly those two files, `git diff --cached --check` passed, and the worktree is clean after commit. The final full frontend/type/build logs above cover this committed source/test snapshot.
