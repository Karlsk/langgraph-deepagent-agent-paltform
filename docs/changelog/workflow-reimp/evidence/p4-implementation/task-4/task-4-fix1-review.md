# Task 4 I1 fix round 1 — independent re-review

Scope: `2e847813ce9c26b85eac3ce3e4a568bc7489a864` → `6bcccc64bfbc44eaded8ad30df823b6c28b5756c`, limited to Important I1 in `task-4-review.md`. Read the complete 483-line review diff, Task 4 brief/global constraints, final fix report, affected registry paths and regression tests. The commit changes only `app/workflow/registry.py` and `tests/unit/workflow/test_version_pinning.py`; the registry SHA-256 matches the fix coverage manifest (`99f3fa1af0107a6fe61eacd7fb0ef85598428eb9c83a1c5fe34f0a19128f0e24`). No production/test/git edits or full-suite rerun in this review.

## Findings

| Original finding | Disposition | Evidence |
| --- | --- | --- |
| I1, old v1 cold compilation follows a later v2 default route | **ADDRESSED** | Registration now owns effective routes by `(id, version)`; `_selected_versions` captures a detached option copy; `_resolve` uses that version's options for both cache matching and cold compilation. The regression asserts actual `a,b,finish` for v1 after v2 registers `a,c` and the compiled cache is cleared, then asserts v2 still takes `a,c,finish`. |
| I1, parent already started before same-version public refresh follows the refreshed child route | **ADDRESSED** | Direct execution enters the fact/option selection under the same `_meta_lock` acquisition as root choice. The selected ContextVar carries both facts and options into the nested run. A refreshed eager compile cannot match the old selected options; an old scoped compile cannot replace the refreshed cache when option identity differs. The recorder-triggered public refresh regression asserts the first child executes `a,b,finish` and the next new run executes `a,c,finish`. |

**New blocking findings: none.** Definition identity checks prevent borrowed options from a different same-version body. Failed eager compilation publishes neither definition nor options; `register_uncompiled` retains existing version options, and deletion removes them. The ContextVar has a paired `finally` reset, including nested and exceptional exits; its registry identity guard remains. The cold and cache-hit paths compare definition, selected child outputs, and effective routes. The frozen public signatures and `_selected_versions(definitions, *, root)` signature are unchanged. No route options enter the business payload or persisted definition snapshot.

## Evidence and limits

The two review reproductions were genuine RED route failures (`a,c,finish` where `a,b,finish` was expected) and then GREEN: `task-4-fix1-red.log` shows 2 failed/17 deselected; `task-4-fix1-green.log` shows 2 passed/17 deselected. The final logs show 112 focused unit passed, 2810 full unit passed, 27 relevant PostgreSQL integration passed, lint passed, and pyright 0 errors/0 warnings. `task-4-fix1-changed-coverage.json` reports 31/31 changed executable lines covered; its source hash matches HEAD. I inspected the logs and commands, without rerunning the suites. These tests support the named interleavings but do not prove every possible concurrent schedule.

Out of scope: the previously recorded host Session/read-connection occupancy observation is unchanged by this two-file fix and remains nonblocking in the original Task 4 review. This re-review does not reopen unrelated Task 4 or Task 6/7 acceptance.

**Spec compliance: PASS for I1 fix scope. Code quality: PASS for I1 fix scope.** Original I1 may be closed; the broader P4 verdict remains with the controller.
