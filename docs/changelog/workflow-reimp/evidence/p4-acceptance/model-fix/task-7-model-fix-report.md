# P4 final scoped fix: shared RunResult data model

Committed source/contract/test snapshot: `2dc51bc3345c469b0ec860dd919fccd927badfa0` (`refactor(workflow): share run result model across recorder and registry`).

## Approved scope and result

User approved scheme B: `models.py` owns the single frozen `RunResult` dataclass beside `ExecutionLog`; `ports.py` and `registry.py` import it. `registry.RunResult` remains the same class object at the old public import path. `RunRecorder.finish_run` retains its exact signature and now resolves with `typing.get_type_hints` at runtime. CONTRACT §2/§3/§4.11/§4.12/§11.3 precisely permits the port to import this shared pure data model while forbidding reverse imports of behavior modules.

Files owned in commit: `app/workflow/models.py`, `app/workflow/ports.py`, `app/workflow/registry.py`, `tests/unit/workflow/test_p4_signature_contract.py`, and only my hunks of `docs/changelog/workflow-reimp/CONTRACT-v2.md`. The controller-owned, uncommitted CONTRACT status-line hunk remains unstaged, as do all controller-owned acceptance documents and evidence.

## TDD and dependency evidence

- Before production changes, the two behavioral tests failed for the expected reasons: `get_type_hints(RunRecorder.finish_run)` raised `NameError: RunResult is not defined`; `models.RunResult` was absent. See `task-7-model-fix-red.log` (2 failed, 3 deselected).
- After the minimal move/import change, the focused contract suite passed. Final `task-7-model-fix-focused-green.log`: 6 passed.
- The later AST import-direction gate walks nested nodes, including `TYPE_CHECKING`, and rejects relative imports or any `app.workflow` dependency other than `models` in `ports`; `models` has no internal imports. The historical `HEAD:ports.py` TYPE_CHECKING import was detected by the same AST traversal shape in `task-7-model-fix-ast-mutation.log`.
- Fresh isolated process imported `ports` without loading `registry`, and `get_type_hints` resolved the shared `RunResult` (`task-7-model-fix-clean-import.log`). Existing exact field/default/signature checks also pass.

## Final checks

| Check | Evidence | Result |
| --- | --- | --- |
| Full unit (`uv run pytest -m unit -q`) | `task-7-model-fix-unit.log` | 2850 passed, 379 deselected |
| Workflow PostgreSQL related tests (27) | `task-7-model-fix-pg.log` | 27 passed |
| Full workflow PostgreSQL (`uv run pytest -q --tb=short tests/integration/workflow`) | `task-7-model-fix-pg-full.log` | 320 passed |
| `make lint` | `task-7-model-fix-lint.log` | passed |
| `make typecheck` | `task-7-model-fix-typecheck.log` | 0 errors, 0 warnings |
| Staged diff whitespace | `git diff --cached --check` | exit 0 |

The database was the previously provisioned P4 disposable `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`; endpoint and live `current_database()/current_user` were checked before test setup (`task-7-model-fix-db-identity.log`). Default sandbox blocked the first local socket attempt with `Operation not permitted`; the approved escalated run completed. No other database was contacted and this worker did not remove or reset the container. All ten command logs were scanned for the exact disposable password, encoded variants, and full URL: zero matches. Hashes are in `task-7-model-fix-log-manifest.json`.

No source or test changes remained after the final unit run. The full PostgreSQL run used the same production code; the final unit run also included the strengthened AST dependency gate.
