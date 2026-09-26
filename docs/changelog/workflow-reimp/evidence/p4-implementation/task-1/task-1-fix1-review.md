### Finding Verdicts

- **Unknown-key regression test could pass because required `inputs_mapping` was absent** — ADDRESSED. `tests/unit/workflow/nodes/test_subworkflow_node.py:181-184` now supplies `"inputs_mapping": {}` and requires `ValidationError` text to contain `bogus`, so the assertion isolates rejection of the unknown field.

### New Breakage in the Fix Diff

- None. The fix changes only this test's input and error match (`tests/unit/workflow/nodes/test_subworkflow_node.py:183-184`).

### Out-of-Scope Observations

- None.

### Verdict

**Fix round:** All findings addressed, no new Critical/Important breakage.

**Checks:** `task1-fix1-focused.log:2` records 47 passing node tests; `task1-fix1-lint.log:2` records lint passing; `task1-fix1-typecheck.log:2` records 0 errors and 0 warnings. The fix report names these same checks. No tests were rerun for this re-review.
