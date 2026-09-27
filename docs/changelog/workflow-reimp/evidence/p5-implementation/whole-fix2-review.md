# P5 second remediation code review

Range: `6aba94a416b37ab67a1e80bc6b2438c58e89104e..94e28f46b8e20899c021701f817620d310feda2c`. I reviewed the two Important findings in `whole-fix-review.md`, the second fix report and supplied diff, the changed code and tests, the original whole review, and the relevant CONTRACT-v2/Spec-P5 clauses. This was a scoped read-only review; I did not rerun the broad suites. The fix report records 3,014 unit and 371 guarded PostgreSQL integration passes, plus clean lint and typecheck.

### Strengths

- `app/services/agents/agent_apps_service.py:130-158` now moves the complete PostgreSQL assigned-XID probe, transaction guard, and rollback to an AnyIO worker. The request Session is used serially across the thread handoff. `abandon_on_cancel=False` waits for worker completion before request cleanup can reclaim that Session; the installed AnyIO implementation shields the active worker wait. The worker then opens a separate Session for the lock, exact snapshot selection, validation, App commit, and refresh.
- `app/services/agents/workflow_bridge.py:196-242` walks only explicit `(workflow_id, version)` references. Missing and malformed descendants cannot become a successful App publication: the partial context yields root-located `SUBWORKFLOW_NOT_FOUND`, and an invalid or absent pin yields `SUBWORKFLOW_CONFIG_INVALID` at the root node's `config/version`. No current, newer, or older child is substituted. A corrupt pinned child is also left unavailable and rejected by the validator; the root snapshot's integrity check remains fail-fast in `_load_published_chat_snapshot`.
- The new PostgreSQL test at `tests/integration/workflow/test_p5_agent_app_pin.py:146-189` delays both the real request Session's `connection()` path and `rollback()` while measuring another coroutine. Its recorded red-to-green result specifically exercises the earlier event-loop stall. The unit test at `tests/unit/agents/test_publish_workflow_app.py:479-512` uses hash-valid historical roots and an available newer child to prove absent and missing pins cannot fall forward. Earlier semantic publish-gate and advisory-lock-order regressions remain in place.

### Issues

#### Critical (Must Fix)

None found.

#### Important (Should Fix)

None found.

#### Minor (Nice to Have)

1. **Cancellation and corrupt-child cases lack direct regression assertions.**
   - File: `tests/integration/workflow/test_p5_agent_app_pin.py:146`; `tests/unit/agents/test_publish_workflow_app.py:479`.
   - The production paths are fail-closed by inspection, but the added tests do not cancel an awaiting publication while its worker holds the request Session, or alter a pinned child's snapshot hash. Those tests would protect the two subtle guarantees against future changes to `abandon_on_cancel` or the partial-context loader.
   - Add focused cases that cancel during a delayed worker call and verify no concurrent Session cleanup/use, and that corrupt a pinned child and verify App publication fails with the root call-site locator and leaves its pin unset. This is follow-up coverage, not a current merge blocker.

### Recommendations

- Keep `abandon_on_cancel=False` and the request Session handoff together; changing one without the other could reintroduce concurrent Session use during cancellation.
- Preserve the distinction between a missing child and a bad root snapshot: missing pinned dependencies receive located validation issues, while the selected root's hash/identity corruption fails at the integrity loader.

### Declined to judge

- P6 streaming, frontend behavior, P8 dispatch limits, and live LLM/Langfuse behavior: outside this P5 remediation.
- The reported full-suite counts: accepted as report evidence, not independently rerun for this read-only review.
- Formal P5 acceptance and documentation status: subsequent `rdp-verification` and delivery work, outside this code review.

### Assessment

**Ready to merge? Yes, for this remediation.** Both Important findings from the first remediation review are resolved in the code, and the original App snapshot validation and lock-order fixes remain effective. The remaining focused test additions would improve future regression detection but do not expose a current failure.
