- **I1 — Preserve known workflow_status when host delivery fails** — ADDRESSED. `app/workflow/api.py:889-912` records `RunResult.status` immediately after the worker returns and includes it in fallback `done.workflow_status` after a publication failure; a pre-result exception leaves the field absent. The fallback still calls `bridge.finish` once, and the accepted bridge's uncertain-finalization path suppresses delivery rather than creating another terminal frame.

### New Breakage in the Fix Diff

None.

### Out-of-Scope Observations

None.

### Checks

- Read the supplied `review-fab0b3a..7b0481d.diff` once and checked the changed pump and regression test against `CONTRACT-v2.md:1152-1155` and `spec-p6-01b-sse.md:53-57`.
- Inspected fix logs: the two post-result cases were RED (`2 failed, 16 passed`), then focused tests passed (`18 passed`); full unit tests passed (`3129 passed, 408 deselected`), lint passed, and typecheck reported 0 errors and warnings. The new test asserts one execution, one failed delivery terminal, retained `success`/`failed` business status, and omission before any result.
- No tests rerun; the recorded focused run covers the amended behavior.

### Verdict

**Fix round:** All findings addressed, no new Critical/Important breakage.
