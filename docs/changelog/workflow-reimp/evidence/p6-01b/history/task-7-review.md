# Spec Compliance

❌ Issues found. Task 7 implements most requested paths, but withholding an already received authoritative task_result until done violates the business-result/delivery distinction and §2.5 full-output projection. The patch also regresses the existing invalid-node-JSON action guard and leaves an audit loading flag stuck across task generations.

⚠️ Cannot verify from this frontend diff: backend creator/admin authorization enforcement, sanitization/10,000-character truncation at the producer, actual cache final-ack uncertainty, real PostgreSQL/checkpointer behavior, and final new-code coverage ≥80%. These remain inherited backend/Task 8 acceptance checks. Same-session checkpoint overlap is explicitly outside this gate.

# Strengths

- `agent-web/src/api/workflow.ts:135` and `:145`: launch and replay use the shared transport helpers, preserving the authorized routes; optional AbortSignal keeps the frozen three-argument call valid.
- `agent-web/src/utils/sse.ts:103`: the 422 change is narrowly confined to preserving the existing JSON error envelope. Existing 401 handling remains before it. The chat call site (`agent-web/src/composables/useChatStream.ts:479–510`) uses its existing onError/catch lifecycle and does not depend on the new response property.
- `agent-web/src/views/workflow/WorkflowExecuteDialog.vue:109–177`: the shared contiguous cursor is reused, replay uses its next contiguous position, and generation/task checks reject stale poll results. Metadata restoration starts at cursor zero, checks owner identity and the root pair, and falls back to an authorized exact-root audit read.
- `agent-web/src/workflow/v2RunOverlay.ts:20–32` and `WorkflowExecuteDialog.vue:72–87`: live identity is run_id plus execution_id, iteration zero survives nullish handling, and child/grandchild instances retain immediate ancestry while locating on the root caller. Completed audit projection is unchanged; its row-ID behavior is retained in the cross-path test.
- `agent-web/src/views/workflow/canvas/WorkflowRunOverlay.vue:31–43`: sanitized process output is rendered as escaped Vue text, independently of full business output in the dialog.

# Issues

## Critical

None found.

## Important

### I1 — Preserve received authoritative business outputs when done is unavailable

`agent-web/src/views/workflow/WorkflowExecuteDialog.vue:88–103` (also `:144`, `:174`): task_result is held only in pendingResult and never rendered until a successful done. A valid contiguous task_init → task_result followed by a lost/unacknowledged done and incomplete replay permanently hides outputs that were already delivered. showRecovery stops polling, and audit cannot reconstruct the untruncated business payload. This is not guessing success from EOF or a child run_finished: task_result itself is the authoritative successful task payload under CONTRACT-v2 §4.16 and spec §2.2/§2.5. Delivery completeness must remain separately unknown/incomplete.

Render/retain the contiguous task_result payload when received while keeping delivery completion distinct; do not claim receipt of done. Add a test with task_result received, no done, and incomplete replay, asserting full outputs remain visible together with recovery/audit messaging. The new `agent-web/tests/workflow/v2-task-stream.spec.ts` test named “does not publish task outputs before a contiguous successful done” currently enshrines the incorrect conflation and needs replacement. Result/executed-event policy should explicitly separate business-result availability from delivery completion.

### I2 — Restore the invalid node JSON guard on publish/run actions

`agent-web/src/views/workflow/WorkflowDesignerView.vue:263`: the changed WorkflowActionsV2 blocked expression removes nodeJsonInvalid, although the former expression included it and surrounding save/canvas/navigation guards still include it. With a clean saved definition, enter malformed node JSON without changing the persisted model; actions can now publish or launch the older definition while an invalid draft is present. A publish reload can discard that draft. This violates Task 7's requirement to preserve P6-01A no-loss editing and publish/run behavior.

Put nodeJsonInvalid back into blocked. Extend the designer invalid-node-text regression to assert publish and task launch remain disabled and no API call occurs until the draft is corrected. The existing unchanged test at `agent-web/tests/views/workflow-designer-v2.spec.ts:160–173` verifies invalid text retention/save/navigation but does not cover these action buttons.

### I3 — Reset audit loading when replacing the task generation

`agent-web/src/views/workflow/WorkflowExecuteDialog.vue:269` with `:218–240`, `:260`, `:288–293`: openTree sets treeLoading=true, but its finally now clears it only if its generation remains current. Starting another run increments generation without resetting treeLoading (neither execute, the props watcher, nor stopDelivery resets it). Thus opening run A's audit, starting run B before A's audit returns, and then receiving B's result leaves B's audit button permanently disabled. The old request correctly cannot mutate B's tree, but must not own B's busy flag indefinitely.

Reset treeLoading when invalidating the generation, retaining the guarded finally so an old completion cannot clear a newer request's state. Extend the existing old-audit/new-result test in `agent-web/tests/workflow-execute-v2.spec.ts` to click B's audit link after A settles and verify B's authorized request is issued. Include the equivalent prop close/reopen generation path if that component remains mounted.

## Minor

- Test output is not pristine: `p6-task7-frontend-full-final2.log:37` contains localstorage warnings, `:100` contains unresolved el-pagination component warnings, and `p6-task7-build-final3.log:75` contains the >500 kB chunk warning. Controller supplied baseline status for warning categories; these are not Task 7 blockers. The implementer report mentions localstorage/Vue Flow/chunk warnings but omits the el-pagination category; retain that category in the evidence summary and associate it with existing baseline evidence.

# Checks and limits

- Read Task 7 brief/context/report, approved Global Constraints verbatim, CONTRACT-v2 §4.16, spec §2.2/§2.5, and frontend README.
- Reviewed the supplied c620a7c..3a60e99 package once in logical sections. The initial whole-file tool response was truncated, so retrieved only the missing middle sections; no git command or source-code modification was performed.
- Named focused outside-diff checks: shared cursor semantics (`agent-web/src/utils/contiguousTaskCursor.ts`); shared SSE chat error consumer (`agent-web/src/composables/useChatStream.ts:470–530`, after targeted sseFetch call-site search); existing invalid-node draft test (`agent-web/tests/views/workflow-designer-v2.spec.ts:160–174`). No broad implementation crawl, new agents, suite rerun, or commit.
- Read retained final gate evidence: frontend log confirms 89 files/897 passing tests at lines 454–455; backend unit log confirms 3151 passed/409 deselected at line 169; type-check log contains vue-tsc invocation without diagnostics; build log ends successfully; lint log reports all checks passed; backend typecheck reports zero errors/warnings. These are existing evidence, not independently rerun results.
- The three blockers follow directly from the changed guards/state transitions and are not resolved by those passing suites. Recommended regression tests are narrow and described per finding above.

# Assessment

**Task quality: Needs fixes.** Most route, identity, replay and owner-isolation work follows the approved design, but authoritative output loss and two UI lifecycle/editor regressions block acceptance.

**Report:** `.superpowers/sdd/2026-09-29-workflow-p6-01b-sse/task-7-review.md`
