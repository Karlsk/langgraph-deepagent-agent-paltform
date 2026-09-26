# P4 M1 scoped final-fix review

Date: 2026-09-26. Reviewed `9c645d2be16d86470d05c6fb107f9e7810dda508..cf6032d8b78d7b73be7615453b232f4d6e61625b` at HEAD `cf6032d8b78d7b73be7615453b232f4d6e61625b`. This review covers only M1 from `docs/changelog/workflow-reimp/p4-final-review.md` and regressions introduced by its six-file fix. It is not a second whole-change review or formal Task 7 acceptance.

## M1 disposition: ADDRESSED

**Spec verdict:** The shared public `SubWorkflowNodeConfig` now strips surrounding whitespace and applies `[A-Za-z0-9_-]{1,64}` to the normalized child ID (`app/workflow/rules.py:52-58`). This matches the existing store whitelist and satisfies P4 spec §3.1 and CONTRACT-v2 §4.8's legal nonempty ID requirement. The public fields and constructor shape remain unchanged. `app/workflow/nodes/subworkflow_node.py:57` uses this same model for direct node construction; `app/workflow/registry.py:564` uses it before offline graph execution. Save validation calls it through `_subworkflow_config` (`app/workflow/validation.py:292-298`), so removing the redundant save-only regex does not loosen that path. Existing save diagnostics remain `SUBWORKFLOW_CONFIG_INVALID`.

**Quality verdict:** No new regression found in the six changed files. The fix changes only child-ID acceptance at the shared boundary and removes the duplicate validator; it retains whitespace normalization. Invalid `../child`, internal-space, and 65-character IDs are covered at the direct public model, offline registry, pure save-validation, and PostgreSQL API layers. The offline test confirms rejection before any run is recorded; the API test confirms 422 with the expected code, no parent version snapshot or reference, and no parent mirror. The save implementation validates before upserting definition rows (`app/workflow/store.py:313-325`), so this failure also precedes parent definition writes. The normalized legal ID case is asserted directly in `tests/unit/workflow/test_rules.py:30-33`, with an existing node-model normalization test in `tests/unit/workflow/nodes/test_subworkflow_node.py:176-179`.

## Evidence and limits

- Read the full `review-9c645d2..cf6032d.diff`, current call-chain source/tests, M1 review finding, frozen contract/spec excerpts, and implementer's final-fix report. `git diff --check` was clean; HEAD matched the fix commit and the tracked worktree was clean before this report.
- The pre-fix RED log records six expected failures for invalid IDs (87 other tests passed). Final logs record 140 focused unit passes, 2,847 full unit passes, four selected PostgreSQL integration passes, passing lint, and pyright with zero errors or warnings. These logs are existing implementer evidence; this reviewer did not rerun broad suites or PostgreSQL.
- The PostgreSQL test checks parent snapshot, reference, and mirror absence rather than querying every parent table directly. Source ordering supplies the additional zero-write conclusion. No finding depends on an untested new behavior outside M1.

**Result:** M1 is closed for scoped code review. Task 7's final seven-dimension acceptance remains separate and pending.
