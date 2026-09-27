### Spec Compliance

- ✅ Spec compliant for Task 4 (`9088cae..a55826d`). `app/workflow/outputs_contract.py:102` supplies the lock-protected run collector and `:127` preserves the frozen extractor signature, field priority, original text, and rejection without fallback. `app/workflow/graph_builder.py:497` records successful marked invocations; ordinary/serial nodes at `:319` and parallel loop bodies at `:590` both use the wrapper without changing BaseNode.
- ✅ `app/workflow/registry.py:295` creates a fresh collector for every invocation, `:314` checks declared outputs before normalization, `:320` extracts before failure handling, and `:331` resets the context token. `:351` passes the finalized success/failed result to `finish_run`.
- ✅ `app/workflow/validation.py:469` enforces missing outlets, required string fields, and supported marker types with precise paths. The five legacy fixture migrations retain their original targets; notably `tests/unit/workflow/test_api.py:1346` retains the exact dangling-edge assertion and `tests/unit/workflow/test_chat_state.py:57` still asserts the original query text.
- ⚠️ Task 8 host consumption/removal of old reply guessing is outside this task, as explicitly recorded in `task-4-report.md:66`. Direct nested-run collector restoration has not been demonstrated by the added tests; see the minor test-evidence finding below.

### Strengths

- `tests/unit/workflow/test_chat_answer.py:40` substitutes only local node execution while retaining BaseNode output validation, the compiled graph, registry, and real scheduling. Tests at `:134`, `:159`, and `:172` exercise actual parallel completion, serial/parallel loop re-entry, and concurrent/sequential isolation, rather than mocking the collector or graph results.
- `tests/unit/workflow/test_chat_answer.py:104` covers invalid explicit fields despite a valid candidate; `:200` checks cleanup after success and failure; `:217` protects validation of other declared required outputs. The failed-audit assertion at `:145` checks the result supplied to the recorder.
- `app/workflow/outputs_contract.py:111` records every candidate, including invalid final text, so later missing/blank/non-string values cannot silently fall back to an earlier reply. The private snapshot leaves public result models and variable namespaces unchanged.

### Issues

#### Critical (Must Fix)

- None identified in this task diff.

#### Important (Should Fix)

- None identified in this task diff.

#### Minor (Nice to Have)

- **P2 — Test-output evidence is not clean:** `.superpowers/sdd/2026-09-27-workflow-p5-chat-memory-publish/task-4-report.md:48` reports 371 SQLite `ResourceWarning`s. The inspected full-run log confirms 2,923 passes and those warnings. This does not negate the pass count, but it prevents describing the validation as pristine; warning emission sites during garbage collection do not establish the allocation owner, so `:66`'s assertion that they are outside Task 4 is not independently established. Track resource cleanup separately and attribute allocations with focused diagnostics before calling them pre-existing; no broad rerun is required for this review.
- **P3 — Nested restoration lacks direct regression evidence:** `tests/unit/workflow/test_chat_answer.py:200` checks restoration only to the default `None`; `:172` exercises separate runs but no parent run invoking a task child. Token set/reset at `app/workflow/registry.py:295` and `:331` is correct by inspection, so this is a coverage gap rather than a demonstrated defect. Add a focused chat-parent/task-child test showing the outer collector survives child success/failure and subsequent parent completion determines the reply.
- **P3 — Completion-order tests rely on scheduling delays:** `tests/unit/workflow/test_chat_answer.py:30`, `:138`, and `:164` assume 80 ms or 30 ms sleep differences establish completion order. Those assumptions can fail under a stalled worker on loaded CI. Use per-test events/barriers to establish the intended order explicitly while retaining the real graph scheduler; the existing concurrency test already uses a barrier.

### Checks and Review Boundaries

- Read the supplied diff once; compared it with Task 4 brief/report, authorized-fixture ledger, CONTRACT-v2 §§4.7/4.9/4.15 and V-12, and Spec-P5 §3/TC-P5-04. No suite was rerun and no production/test code or Git state was changed.
- Named outside-diff risk: nested calls could disturb caller context. Inspected `app/workflow/nodes/subworkflow_node.py:69`–`:86`; execution delegates to the injected runner and returns its result without directly mutating the Answer collector. This supports the ownership design but does not replace the missing nested regression.
- The registry diff ends mid-finalization. Read only its continuation at `app/workflow/registry.py:337`–`:352` to confirm status is placed into `RunResult` before `finish_run`.
- Inspected the end of `/private/tmp/p5-t4-unit-green.log`, confirming `2923 passed, 379 deselected, 371 warnings` and the coverage XML output path. Lint/typecheck and coverage percentages remain the implementer's recorded evidence (`task-4-report.md:50`–`:54`), not independently rerun checks.

### Assessment

**Task quality: Approved.** The implementation matches the scoped contract, preserves the frozen template, and tests real execution paths. The remaining findings concern test determinism, one targeted coverage gap, and warning attribution; none demonstrates incorrect Task 4 behavior.

### Scoped Follow-up Review — `a55826d..f3b0d41`

- **Spec Compliance: ✅ Compliant.** The follow-up diff changes only `tests/unit/workflow/test_chat_answer.py`; production contracts and failure propagation remain unchanged.
- **Task Quality: Approved.** All three prior Minor findings are addressed for this task; no new blocking finding was identified in the scoped diff.
- **Completion-order finding closed:** `tests/unit/workflow/test_chat_answer.py:53` creates per-test Events keyed by node and iteration. The observer at `:69` calls the original collector write before releasing the next invocation at `:77`; therefore gates order actual writes, including repeated instances of the same loop node. `:170` and `:201` retain real parallel graph execution and no longer use sleeps.
- **Nested-restoration finding closed:** `tests/unit/workflow/test_chat_answer.py:258` invokes a real registered task through the chat parent's SubWorkflowNode for both child success and failure. `:292` checks that the caller's existing candidate survives unchanged, and `:307`–`:317` assert distinct child identity, restored parent identity, the next parent answer, child/parent audit statuses, and final cleanup. The test-only failure recovery at `:291` permits observing a subsequent parent completion; it does not alter production behavior or pretend that unmodified production parents recover from child failure.
- **Warning-evidence finding closed with historical limitation retained:** `task-4-report.md` withdraws the unsupported allocation-owner attribution and preserves the earlier 371 warnings. Its follow-up distinguishes non-recurrence from proof of cause or repair. The inspected `/private/tmp/p5-t4-review-unit.log` ends with **2925 passed, 379 deselected in 57.42s**, with no reported warnings; `/private/tmp/p5-t4-review-focused.log` confirms **26 passed in 3.05s**. The historical coverage-run resource ownership remains unestablished, as now clearly reported.
- **Checks:** Read the supplied follow-up diff once and the updated report; inspected only the two named validation-log tails. No test rerun, production edit, Git mutation, or subagent dispatch occurred.
