# P4 Task 1 implementation report

**Status:** DONE. Commits: `60467b9 feat(workflow): define subworkflow rules and strict configuration` and `0072555 test(workflow): require explicit subworkflow mappings in integration fixtures`. Started from approved Task 1 base `3f22711`; controller's documentation-only commit `f32bb8d` landed during work and was not modified here.

## Implemented

- Added pure `app/workflow/rules.py` with the four frozen §4.14 signatures, `MAX_DEPTH = 3`, and the private `_version_paths` pinned-version traversal. Cycle detection returns stable members using a path stack; depth counts the root as one and terminates at repeat edges. Version paths keep separate branches and preserve invalid terminal edges for later diagnostics.
- Defined strict `SubWorkflowNodeConfig` in the pure rules module and re-exported that same class from `app.workflow.nodes.subworkflow_node`. `inputs_mapping` is required even when empty; `version` and `timeout` reject bool/string coercion and nonpositive integers. Existing workflow ID blank/whitespace handling is preserved.
- Added pure P4 definition fixtures and tests for kind, cycle, depth, mapping, strict config, and pinned-version paths. Updated old unit fixtures in the bridge and node factory to pass explicit empty mappings. Runtime pin rejection remains Task 4 scope.

## TDD evidence

All test commands sourced `.superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh` (offline/test environment) before execution. Complete output is in task1-named logs in this directory.

| Stage | Command | Exit | Evidence |
| --- | --- | ---: | --- |
| RED rules | `uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/nodes/test_subworkflow_node.py -q` | 2 | `task1-red.log`: collection failed because `app.workflow.rules` did not yet exist. |
| RED config | `uv run pytest -m unit tests/unit/workflow/nodes/test_subworkflow_node.py -q` | 1 | `task1-red-config.log`: 9 expected failures from implicit mapping and permissive/nonpositive numeric fields; 38 existing cases passed. |
| RED cycle edge | `uv run pytest -m unit tests/unit/workflow/test_rules.py::test_cycle_members_are_complete_when_dfs_paths_rejoin -q` | 1 | `task1-red-cycle.log`: returned `['a', 'b']` instead of `['a', 'b', 'c']`; fixed with complete strongly connected component traversal. |
| RED pure export | `uv run pytest -m unit tests/unit/workflow/test_rules.py::test_config_export_is_shared_with_pure_rules -q` | 1 | `task1-red-export.log`: pure module lacked the config class; moved the class there and kept node export identity. |
| RED depth edge | `uv run pytest -m unit tests/unit/workflow/test_rules.py::test_depth_still_reports_an_independent_deep_branch_beside_a_cycle -q` | 1 | `task1-red-depth.log`: cycle in one component hid depth violation `z` in another; fixed per-path cycle guard. |
| GREEN focused | `uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/nodes/test_subworkflow_node.py tests/unit/workflow/nodes/test_factory.py tests/unit/agents/test_workflow_bridge.py -q` | 0 | `task1-green-focused.log`: 101 passed. |
| GREEN coverage | `uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/nodes/test_subworkflow_node.py --cov=app.workflow.rules --cov-report=term-missing -q` | 0 | `task1-coverage.log`: 68 passed; `rules.py` 93% coverage (122 statements, 8 missed). |

## Required gates

| Command | Exit | Result / log |
| --- | ---: | --- |
| `uv run pytest -m unit` | 0 | 2746 passed, 328 deselected in 56.27s; `task1-unit.log`. First attempt exposed 8 old fixtures lacking explicit mapping; those were updated before this green run. |
| `make lint` | 0 | All checks passed; `task1-lint.log`. |
| `make typecheck` | 0 | 0 errors, 0 warnings, 0 informations; `task1-typecheck.log`. |
| `uv run ruff format --check` on seven changed source/test files | 0 | 7 files already formatted; `task1-format.log`. |
| `git diff --cached --check` | 0 | No whitespace errors before commit. |

## Self-review and concerns

Reviewed the staged diff, frozen signatures, same-class export identity, exception family, no DB import, and Task 1 file scope. The only additional files in the first commit were two necessary legacy unit fixture call sites authorized by the task. No database, network, or LLM was used for the implementation/unit tests. No production relaxation was added for older fixtures.

## Integration fixture follow-up

The controller's disposable-PostgreSQL baseline (`p4-pg-baseline.log`) exposed 14 legacy integration failures caused by omitted `inputs_mapping` in `test_fix01_persistence.py` and `test_p3_langfuse_offline.py`. I changed only those two fixture configs to pass explicit `{}`; assertions and production behavior are unchanged.

The first rerun sourced both `environment.sh` and `database-environment.sh`, then executed `uv run pytest -m integration tests/integration/workflow`; it exited 1 because this agent's sandbox denied loopback access to `127.0.0.1:15449` (`Operation not permitted`). The command was rerun with approved sandbox escalation against the controller-provisioned disposable database and exited 0: **269 passed in 55.91s** (`task1-integration.log`). No real network/LLM calls were introduced by the fixture change.

After the fixture edit, `make lint` exited 0 (`task1-lint-after-integration-fixtures.log`), `make typecheck` exited 0 with 0 errors/warnings (`task1-typecheck-after-integration-fixtures.log`), and `uv run ruff format --check` on the two changed integration files exited 0 (`task1-format-integration-fixtures.log`). The earlier full unit result remains 2746 passed; only integration fixtures changed afterward.

## Review fix round 1

Commit: `3050de8 test(workflow): isolate unknown subworkflow config field`.

The independent review found one false-positive test: `test_extra_field_forbidden` omitted the now-required `inputs_mapping`, so its `ValidationError` could come from the missing field even if unknown fields were accepted. I supplied `"inputs_mapping": {}` and matched `"bogus"` in the error. With `extra="ignore"`, this otherwise valid config would no longer raise, so the revised assertion catches the intended regression. No production code or other assertions changed.

Commands (all sourced `environment.sh` first) and results:

| Command | Exit | Output |
| --- | ---: | --- |
| `uv run pytest -m unit tests/unit/workflow/nodes/test_subworkflow_node.py -q` | 0 | 47 passed in 1.47s; `task1-fix1-focused.log`. |
| `make lint` | 0 | All checks passed; `task1-fix1-lint.log`. |
| `make typecheck` | 0 | 0 errors, 0 warnings, 0 informations; `task1-fix1-typecheck.log`. |
| `git diff --check` | 0 | No whitespace errors. |

Self-review: the submitted value now satisfies every required field other than the intentional unknown `bogus`, and the error assertion names that field. The diff is confined to this one test; the controller's untracked evidence directory was untouched.
