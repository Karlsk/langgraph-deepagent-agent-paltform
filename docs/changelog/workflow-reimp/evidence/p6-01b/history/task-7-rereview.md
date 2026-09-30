### Finding verdicts

- **I1 — Preserve received authoritative business outputs when done is unavailable** — **ADDRESSED**. `agent-web/src/views/workflow/WorkflowExecuteDialog.vue:88-99` projects a contiguous `task_result` into `result` and emits `executed` immediately, while `deliveryStatus` changes only on `done`. Lines 288-293 retain full outputs, show unconfirmed delivery/recovery text, and keep the authorized tree link. `agent-web/tests/workflow/v2-task-stream.spec.ts:187-203` covers a result followed by incomplete replay without `done`. This matches CONTRACT-v2 §4.16 and spec §2.2/§2.5: `task_result` is the business payload and `done` is the delivery terminal. The `executed` consumers at `WorkflowDesignerView.vue:262` and `WorkflowListView.vue:137` select the known run and refresh the list; neither asserts receipt of `done`.
- **I2 — Restore the invalid node JSON guard on publish/run actions** — **ADDRESSED**. `agent-web/src/views/workflow/WorkflowDesignerView.vue:262` includes `nodeJsonInvalid` in the actions' `blocked` expression. `agent-web/tests/views/workflow-designer-v2.spec.ts:170-177` checks disabled publish/run controls, absence of the two API calls, and preservation of the invalid draft text.
- **I3 — Reset audit loading when replacing the task generation** — **ADDRESSED**. `agent-web/src/views/workflow/WorkflowExecuteDialog.vue:186,222` clears `treeLoading` on prop close/reopen and new execution; line 267 keeps the old completion generation-guarded. `agent-web/tests/workflow-execute-v2.spec.ts:111-173` covers old audit success/failure followed by a new task, and overlapping audit calls across close/reopen.

### New breakage in the fix diff

None at Critical or Important severity. The fix changes only the reported result timing, editor guard, audit busy flag, and covering tests. The earlier `executed` event now denotes availability of the authoritative business result, consistent with the binding event contract and its current consumers.

### Out-of-scope observations

None newly identified. Backend authorization, persistent audit/checkpointer behavior, and coverage acceptance remain outside this frontend fix diff, as recorded in the original task review.

### Checks

- Read the prepared `3a60e99..4d9de16` review package; no git diff, checkout, index, HEAD, or source mutation.
- Inspected CONTRACT-v2 §4.16, spec §2.2/§2.5, changed source and tests, and immediate `executed` consumers. No unresolved code doubt required a new test run.
- Confirmed retained fix logs: focused Vitest 58/58, full frontend 898/898, backend unit 3151 passed, lint passed, pyright zero errors/warnings; frontend type-check and build command logs completed without diagnostics/build failure. These are cited run artifacts, not independently rerun tests.

### Verdict

**Fix round: All findings addressed, no new Critical/Important breakage.**
