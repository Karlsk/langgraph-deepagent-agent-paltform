# P3 consolidated final fix report

Date: 2026-09-25. Base HEAD: `83c2c5665d1aefeb58756699f9abba5283734cd4` on `workflow-reimp`. Scope: I1 snapshot preservation and descriptive M1 only. All commands sourced this workspace's `test-env.sh`; PostgreSQL tests used the existing fixture's URL and live identity guards for `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`. No migration, ambient service, real LLM, push, or merge was run.

## Changes

- `_sanitize_snapshot` now recognizes only the exact `nodes[*].config` position of `llm` and `react` nodes for typed `max_tokens`, `api_key_env`, and `base_url_env` values. The latter are environment-variable names, not credential values. Generic mappings, including nested `extra_params`, node inputs, and root config, still mask secret-named literal values. Runtime payload sanitization is unchanged.
- A real persisted-row regression reparses `WorkflowDefinition` and `LLMConfig` / `ReactConfig`, compares safe configuration, and checks root env/provider references, schema fields, template input, and three literal canaries. Existing snapshot literal/container/composed-code tests remain in the full recorder module.
- Updated descriptions in `workflow_run.py`, `ports.py`, and CONTRACT-v2 §4.17 for the existing lifecycle, mode, trigger, and model invocation behavior. No public signature, schema, or runtime semantics changed.

## TDD and checks

All retained `final-fix-*` logs and adjacent `.command.json` records are in this workspace. The command recorder saved each tested command's actual exit status and UTC start/end times.

| Stage | Command (after sourcing `test-env.sh`) | Exit | Result / log |
| --- | --- | ---: | --- |
| Initial RED | `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -k persisted_llm_snapshot -q` | 1 | Expected `LLMConfig.max_tokens` `int_parsing` failure from stored `***REDACTED***`; `final-fix-red-pg.log` |
| Initial GREEN | Same focused integration selector | 0 | 1 passed, 5 deselected; `final-fix-green-pg.log` |
| Focused unit | `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 0 | 11 passed; `final-fix-focused-unit.log` |
| React RED | Same focused integration selector after adding React parameter | 1 | 1 failed (same `max_tokens` corruption), 1 passed, 5 deselected; `final-fix-react-red-pg.log` |
| Final recorder integration | `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 0 | 7 passed, including existing masking regressions; `final-fix-final-pg.log` |
| Final full unit | `uv run pytest -m unit -q` | 0 | 2715 passed, 319 deselected; `final-fix-final-unit.log` |
| Final lint | `make lint` | 0 | All checks passed; `final-fix-final-lint.log` |
| Final typecheck | `make typecheck` | 0 | 0 errors, 0 warnings; `final-fix-final-typecheck.log` |

An initial unprivileged PostgreSQL attempt exited 1 with `Operation not permitted` before fixture setup; the same RED selector was then rerun with formal local-test escalation and failed on the intended assertion. The first attempt's log was overwritten by that rerun, so its output is retained only in the execution transcript, not in a separate file. That first attempt did not contact or modify a database. `git diff --check` exited 0.

## Self-review and remaining limit

The exemption is anchored to top-level DSL `nodes[*]`, requires node type `llm` or `react`, and accepts only the documented scalar types. It does not extend to arbitrary `*_env` payload keys or nested mappings. M2 remains the reviewed bounded limitation: a direct recorder call given invalid Python source may preserve its literal because AST parsing fails; normal engine validation rejects such source before recorder start. No ambiguous regex fallback was added. Formal whole-P3 acceptance and independent scoped review remain controller-owned.

Commit: `23c1234` (`fix(workflow): preserve LLM audit snapshot configuration`).
