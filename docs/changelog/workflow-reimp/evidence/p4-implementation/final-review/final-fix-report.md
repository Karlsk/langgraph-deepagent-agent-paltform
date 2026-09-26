# P4 final-review M1 fix

Base: `9c645d2be16d86470d05c6fb107f9e7810dda508` on `workflow-reimp`. Scope: M1 only; no public signature, root DSL identifier policy, store guard, or business execution change beyond rejecting invalid child IDs at the shared config boundary.

Source commit: `cf6032d8b78d7b73be7615453b232f4d6e61625b` (`fix(workflow): validate subworkflow IDs in shared config`). The tracked worktree was clean after commit.

The pure `SubWorkflowNodeConfig` now strips surrounding whitespace and enforces the existing `[A-Za-z0-9_-]{1,64}` rule. The redundant child-ID check in save validation was removed. Model, offline registry, save validation, and PostgreSQL API regressions cover `../child`, an ID with an internal space, and a 65-character ID. A valid ID with surrounding whitespace remains normalized. Invalid offline definitions fail during compilation before any run starts or child business executes; invalid saves retain `SUBWORKFLOW_CONFIG_INVALID` and create no parent snapshot, reference, or mirror.

Evidence in this private directory:

The focused RED invocation was `source .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh; uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/test_version_pinning.py tests/unit/workflow/test_subworkflow_validation.py -q --tb=short` (exit **1**, expected failures). The focused GREEN invocation was `source .superpowers/sdd/2026-09-26-workflow-p4-subworkflow-contract/environment.sh; uv run pytest -m unit tests/unit/workflow/test_rules.py tests/unit/workflow/nodes/test_subworkflow_node.py tests/unit/workflow/test_version_pinning.py tests/unit/workflow/test_subworkflow_validation.py -q --tb=short` (exit **0**). Each command's output was redirected to its corresponding `final-fix-*.log` file listed below; the shell returned the pytest exit code after displaying the log tail.

| Command | Result | Log |
|---|---|---|
| Focused unit before implementation (`test_rules.py`, `test_version_pinning.py`, `test_subworkflow_validation.py`) | RED: 6 expected failures, 87 passes; direct model and offline parent accepted all three IDs | `final-fix-red.log` |
| Focused unit after implementation (`test_rules.py`, `nodes/test_subworkflow_node.py`, `test_version_pinning.py`, `test_subworkflow_validation.py`) | 140 passed | `final-fix-focused.log` |
| `uv run pytest -m unit -q --tb=short` | 2847 passed, 379 deselected | `final-fix-unit.log` |
| `make lint` | passed | `final-fix-lint.log` |
| `make typecheck` | 0 errors and warnings | `final-fix-typecheck.log` |
| `uv run pytest -m integration tests/integration/workflow/test_p4_save_contract.py -k 'invalid_child_id_save_reports_config_error_without_writes or warnings_coexist_and_bad_config_has_zero_persistence' -q --tb=short` | 4 passed, 15 deselected on the owned identity-guarded PostgreSQL test resource | `final-fix-pg.log` |
| `git diff --check` | passed | final diff inspection |

The first broad unit/lint run after adding the PostgreSQL test hit an assertion syntax typo in that new test; it was corrected and both gates were rerun successfully. The initial failing unit and lint outputs were written to `final-fix-unit.log` and `final-fix-lint.log`, then overwritten by the successful reruns at those same paths. No separate on-disk copy of those initial outputs was retained; their exit codes were **2** and **2**, respectively. Type checking also passed after the correction. All test commands sourced the private offline `environment.sh`; the PostgreSQL command additionally sourced `database-environment.sh` without printing it. A scan of the final-fix logs for password/DSN markers returned no matches. No push, merge, resource cleanup, independent scoped review, or formal acceptance was performed by this implementer.
