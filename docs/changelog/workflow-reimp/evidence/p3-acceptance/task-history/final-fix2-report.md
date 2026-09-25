# P3 additional I1 fix report

Date: 2026-09-25. Base: `23c123487f5b82d693382b701df0314e1c26d37f` on `workflow-reimp`. This user-authorized second fix addresses the coercible `max_tokens` gap found by `final-fix-review.md`. M1 was already closed; M2 remains the approved bounded limitation. Only `db_run_recorder.py` and its integration test changed.

## Change and self-review

The persisted snapshot redactor now asks the actual `LLMConfig` or `ReactConfig` model to validate an exact `nodes[*].config` mapping before preserving its documented `max_tokens`, `api_key_env`, and `base_url_env` slots. It leaves accepted raw values and types intact, including values that the model coerces at execution. If the config is invalid, the generic secret-key masking remains active. The exemption is limited to `llm` and `react` at the exact DSL path; nested `extra_params`, node inputs, root config, and runtime audit payloads keep their existing masking. Model validation errors are not logged or persisted. No public API, schema, or validation contract changed.

The real PostgreSQL snapshot regression reparses `WorkflowDefinition` and the relevant node config. It checks the raw value and exact type for `123`, `"123"`, `123.0`, `true`, and `null` on both node types, plus safe config equivalence, root env/provider references, templates, schema fields, and non-config credential canaries. A separate invalid `max_tokens` canary remains masked. The full recorder module retains literal, container, and composed-code masking regressions.

## TDD and verification

All commands sourced the workspace `test-env.sh`. PostgreSQL commands used the identity-guarded disposable `127.0.0.1:15449/workflow_fix01_test` as `workflow_test`; no ambient database, migration, live LLM, or live telemetry was used. Each command has a unique `final-fix2-*` log and adjacent `.command.json` with actual process exit and UTC timestamps. Failed RED evidence was not overwritten.

| Stage | Command after sourcing `test-env.sh` | Exit | Result / log |
| --- | --- | ---: | --- |
| RED | `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -k 'persisted_llm_snapshot or invalid_max_tokens_literal' -q` | 1 | 6 failed for coercible string/float/bool across LLM/React; 5 passed, 5 deselected; `final-fix2-red-pg.log` |
| GREEN | Same focused integration selector | 0 | 11 passed, 5 deselected; `final-fix2-green-pg.log` |
| Focused unit | `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q` | 0 | 11 passed; `final-fix2-focused-unit.log` |
| Full recorder integration | `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q` | 0 | 16 passed; `final-fix2-recorder-pg.log` |
| Full unit | `uv run pytest -m unit -q` | 0 | 2715 passed, 328 deselected; `final-fix2-unit.log` |
| Lint | `make lint` | 0 | All checks passed; `final-fix2-lint.log` |
| Typecheck | `make typecheck` | 0 | 0 errors, 0 warnings; `final-fix2-typecheck.log` |

`git diff --check` exited 0. M2 remains: a direct recorder call with invalid Python source can retain a literal after AST parse failure, while the normal engine rejects the invalid source before `start_run`. No regex fallback was added. Independent scoped review and formal whole-P3 acceptance remain controller-owned.

Commit: `176a48d` (`fix(workflow): preserve coercible audit snapshot token limits`).
