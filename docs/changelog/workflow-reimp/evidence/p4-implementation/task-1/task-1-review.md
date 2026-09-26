### Spec Compliance

- ❌ Issues found: Task 1 implements the four frozen §4.14 functions (`app/workflow/rules.py:34`, `:40`, `:79`, `:102`), the strict §4.8 config (`app/workflow/rules.py:15-31`), the shared old export (`app/workflow/nodes/subworkflow_node.py:39`), and pinned path traversal (`app/workflow/rules.py:133-166`). The required extra-key test does not isolate that requirement: `tests/unit/workflow/nodes/test_subworkflow_node.py:181-184` omits `inputs_mapping`, so it gets a `ValidationError` even if `extra="forbid"` is removed. Make the mapping explicit and match the extra field in the error.
- ⚠️ Cannot verify from this Task 1 diff: save-time normalization/422 diagnostics and runtime pin enforcement are assigned to later tasks, per `task-1-brief.md` and `docs/changelog/workflow-reimp/spec-p4-subworkflow-contract.md:58-96,163-175`. The pure helpers are not yet integrated with those paths.

### Strengths

- `app/workflow/rules.py:15-31` keeps strict config validation in a pure module; `app/workflow/nodes/subworkflow_node.py:39` preserves the public class identity without pulling execution code into save validation.
- `app/workflow/rules.py:40-77` computes complete, stable cycle members, including a self-loop; `:79-99` counts the root and stops cyclic recursion. `tests/unit/workflow/test_rules.py:35-67` exercises the corresponding boundaries.
- `app/workflow/rules.py:133-166` follows selected `(workflow_id, version)` paths separately and retains repeated-ID, missing-snapshot, and overdepth terminal edges. `tests/unit/workflow/test_rules.py:95-122` checks pinned-version and independent-branch behavior.
- `app/workflow/rules.py:102-130` checks required/extra mapping keys and static literal shapes while deferring ref resolution. `tests/unit/workflow/test_rules.py:70-92` covers representative values.

### Issues

#### Critical (Must Fix)

- None.

#### Important (Should Fix)

- `tests/unit/workflow/nodes/test_subworkflow_node.py:181-184`: plan-mandated extra-key regression test is a false positive because the candidate config also lacks required `inputs_mapping`. Include `"inputs_mapping": {}` and assert the error names `bogus`; this makes the test fail if the production `extra="forbid"` rule regresses.

#### Minor (Nice to Have)

- None.

### Assessment

**Task quality:** Needs fixes

**Reasoning:** Production rules and interfaces match this task's frozen scope, and no other implementation defect was found in the patch. The extra-key test does not prove one explicit Task 1 acceptance condition, so the task should pass the gate after that targeted correction.

**Checks:** Inspected review package `review-3f22711..0072555.diff` (the tool truncated its first display, so I read the omitted middle section), the Task 1 brief/global constraints, CONTRACT v2.5.0 §4.8/§4.14 and P4 spec §3/TC-P4-01/05. Focused outside-diff checks: `app/workflow/dsl.py:34-57` and `app/workflow/graph_builder.py:647-669` for FieldDef required/default semantics; `app/workflow/validation.py:1055-1110` for ref-type delegation. Existing logs show 2746 unit tests passed (`task1-unit.log:143`), 269 workflow integration tests passed (`task1-integration.log:30`), `rules.py` coverage 93% (`task1-coverage.log:7`), lint passed (`task1-lint-after-integration-fixtures.log:2`), and pyright 0 errors/0 warnings (`task1-typecheck-after-integration-fixtures.log:2`). No suites were rerun.
