# Historical raw evidence inventory — controller read-only inspection

Inspected /private/tmp candidate filenames and summary/footer/test-path evidence on 2026-09-30, before Task 8. This is an inventory, not regeneration or acceptance.

## SSE artifacts found

- p6-01b-baseline-unit.log: 3046 passed/405 deselected/65.45s, matches original offline baseline ledger.
- p6-task2-red2.log: actual test_answer_stream_policy.py path, one failed/1.04s; corresponds self-review reset regression, not the initial six-behavior RED.
- p6-task2-usage-red.log: actual test_answer_stream_policy.py path, one failed/1.21s; corresponds custom-base-URL stream usage fix RED.
- p6-task2-unit-final.log: 3075 passed/405 deselected/61.65s, matches initial Task 2 commit report.
- p6-task2-review-unit-final.log: 3080 passed/405 deselected/133.19s, matches reviewed fix report.
- p6-task2-unit.log: intermediate3073 pass, p6-task2-review-unit.log:3080 pass/72.20s; classify intermediate only, do not substitute for selected final reports.

Inspect each complete file for credentials and scope before durable copying. An identified footer is not a claim that original invocation metadata is complete; supplement provenance from report/ledger explicitly.

## Exclude overlapping older artifacts

- p6-task1-coverage.json timestamp2026-09-28T10:06:36, files core/config.py + workflow/api.py/store.py/validation.py; this is earlier P6-01A work, not SSE Task1.
- p6-task1-review-coverage.json timestamp2026-09-28T10:29:23, files services/llm/provider_service.py + workflow/api.py; likewise earlier P6-01A. Corresponding sqlite coverage databases must also be excluded.
- p6-task2-fix4-tests.log (69 focused/748 frontend) and fix5-tests.log (69/750 frontend), fix5-build.log are frontend P6-01A artifacts, not backend SSE Task2.
- p6-task3-*-red.log files in /private/tmp predate/overlap frontend P6-01A task naming; use the SSE Task3 raw logs already in this workspace instead.

## Missing original raw output

No /private/tmp raw SSE Task1 log or Task2 initial six-case RED was found by these bounded prefix inventory checks. Task reports and independent review records remain available; do not invent raw output or manufacture RED by deleting implementation. Final-snapshot behavior/coverage must independently pass; report historical raw-evidence limits distinctly.
