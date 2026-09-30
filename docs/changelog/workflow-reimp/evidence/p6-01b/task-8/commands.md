# Task 8 command and exit ledger

Working directory: repository root, unless frontend row says `agent-web`. All product Python/pytest/import commands used `/private/tmp/p6-task8-env.sh` (durable copy `p6-task8-env.sh.txt` / `backend-env.sh.txt`): APP_ENV=test, LANGFUSE_TRACING_ENABLED=false, UV_NO_SYNC=1, UV_OFFLINE=1, explicit UV_CACHE_DIR, actual pre-existing TIKTOKEN_CACHE_DIR, readiness `tiktoken.get_encoding('cl100k_base')`, verification-only `sitecustomize` PYTHONPATH. `UV_OFFLINE` alone is not a library network guard. PG commands additionally set P6_ALLOW_PG=1 and source the unchanged private environment without displaying its values. Only literal 127.0.0.1:15449 / workflow_fix01_test / workflow_test is allowed; fixture checks the live identity. Existing container label was reconfirmed codex.task=workflow-p6-editor. No real LLM or outside service is needed.

Final guard denies DNS before resolver calls and network socket connects, plus psycopg class/module and native psycopg2 entrypoints before libpq. AF_UNIX remains allowed for local process tooling. Python child processes inherit PYTHONPATH and the guard unless they explicitly isolate/override it; no claim covers arbitrary non-Python executables or code deliberately bypassing this verification bootstrap. Negative smoke exercises aliases, pool connection classes, DNS/socket paths and an inheriting Python subprocess. The final test code does not use real external models. Frontend tests use their established request mocks and two workers; the Python guard does not instrument Node.

## Behavior and exploratory sequence

Commands below abbreviate the unchanged environment wrapper as `ENV`; `PG ENV` additionally means the guarded local endpoint and reviewed sandbox escalation. Logs are retained by basename with `p6-task8-` prefix unless stated otherwise. Exit values came from tool completion, not guessed from log tails.

| Run | Command after wrapper / raw log | True exit / meaning |
|---|---|---|
| API feasibility first attempt | `uv run python /private/tmp/p6-task8-exp.py`; exp-attempt1.log.gz | 1: sandbox TCP denial, not behavior RED |
| API feasibility reviewed retry | same PG command; exp-attempt2.log.gz | 0: feasibility closed before dependent coding |
| checkpoint RED | `uv run pytest -q tests/integration/agents/test_chat_turn_isolation.py`; checkpoint-red.log.gz | 1: pool and single saver lose completed q2 pair |
| recovery RED | same file `-k lost_guard`; loss-red.log.gz | 1: old question resumed rather than new question |
| metadata RED | `uv run pytest -q tests/unit/agents/test_task_buffer_replay.py -k authorization_reads`; metadata-red.log.gz | 1: both adapters touch event payload during metadata authorization |
| checkpoint GREEN | integration isolation file; checkpoint-green2.log.gz | 0: 4 passed |
| full dict parity | chat SSE focused same-task replay case; parity.log.gz | 0: 1 passed |
| product-chain setup attempt | new product-chain integration file; product1.log.gz | 2: incorrect ORM symbol import, not RED |
| product-chain GREEN | same file; product2.log.gz | 0: 5 shapes passed |
| focused unit | guard/chat/replay files; focused2.log.gz | 0: 37 passed |
| frontend setup attempt | path initially written relative to wrong cwd; front-focused.log.gz | 1: no test file found, not RED |
| frontend cross-path | `npm test -- tests/views/workflow-p6-sse-cross-path.spec.ts --maxWorkers=2`; front-focused2.log.gz | 0: 1 passed |
| lint preflight | `make lint`; lint-preflight.log.gz | 1: missing test docstring, corrected |
| type preflight | `make typecheck`; type-preflight.log.gz | 2: four typing errors in new connection factory, corrected |
| type correction | `make typecheck`; type-preflight2.log.gz | 0 |
| initial unit coverage | `uv run pytest -m unit --cov=app --cov-report=json:/private/tmp/p6-task8-unit-coverage.json -q`; unit-final1.log.gz | 0: 3156 passed / 418 deselected / 318 warnings; incomplete bootstrap, NOT final outward-isolation proof |
| integration diagnosis 1 | full relevant integration with coverage; integration-final1.log.gz | 130 interrupted: obsolete revision/meta assertions and driver guard gap diagnosed; partial failures/errors retained |
| narrow fixture correction | affected migration/history/audit files; integration-diagnosis2.log.gz | 0: 52 passed; before final DNS guard |
| integration diagnosis 2 | full relevant integration with coverage; integration-final2.log.gz | 130 interrupted after 86 passed; final DNS guard had not been installed at process startup |
| static guard discovery | static.py; static.log.gz | 1: unpatched psycopg alias reached sandbox denial, not isolation proof |
| guard refinements | static2.log.gz, static3.log.gz | 0, 0: intermediate alias/native checks, superseded by complete final bootstrap |
| final negative smoke | `uv run python /private/tmp/p6-task8-guard-smoke.py`; guard-smoke.log.gz | 0: resolver/socket/module/class/native/pool/subprocess denials |
| bounded warning provenance | `uv run python /private/tmp/p6-task8-warning-probe.py`; warning-probe.log.gz | 0: exact unchanged original/current SQLite fixture reproduces warning category |
| DB interruption recovery checks | `uv run python /private/tmp/p6-task8-db-status.py`; db-after-interrupt.log.gz, db-after-interrupt2.log.gz | 0, 0: live isolated identity and original w9 revision preserved |

## Final snapshot gates

The final result table is in `task-8-report.md`; raw logs use final suffixes. Final integration and unit coverage files replace intermediate scratch JSON; durable raw output keeps each attempt separately. The source snapshot hashes bind all changed source/tests (relative to original SSE base), and artifact-manifest.json binds supporting logs/probes/coverage. No scratch cleanup is required or performed before persistence.

### Late self-review and broad integration outcome

- `acquisition-red.log.gz`: exact new acquisition-cancellation test, exit **1**, uncertain lease returned without close (1 failed / 1 deselected). `acquisition-green.log.gz`: exit **0**, original three guard cases passed; final suite includes the later added driver-error parameter cases too.
- `integration-final3.log.gz`: complete guard, broad relevant integration with coverage, exit **1**, **390 passed / 1 failed / 1 warning** in 965.97s. Failure was the new pool overlap test's 10s post-release watchdog; the full failure/teardown evidence is retained, with credentials redacted. It is not represented as an all-green broad run.
- Narrow follow-up: only test watchdog/repr and uncertain-acquisition cleanup changed. Final `focused-pg-final.log.gz`, `uv run pytest -q tests/integration/agents/test_chat_turn_isolation.py tests/integration/workflow/test_p6_sse_product_chain.py -W error::ResourceWarning --cov=app --cov-report=json:/private/tmp/p6-task8-focused-pg-coverage.json`, exit **0**, **9 passed** in 60.44s. The controller authorized scoped affected reruns after this narrow correction while retaining applicable unchanged broad-pass evidence; independent review and formal verification still decide whether the evidence is sufficient.
- `source-snapshot-before-cancellation.json` preserves the earlier production hashes. Comparing them to final code showed only `app/services/agents/turn_guard.py` changed. Coverage union explicitly discards that file's pre-fix broad-integration hits; final unit and final focused-PG reports supply final-source execution for it.
- `lint-final3.log.gz` and `type-final2.log.gz`: final-source `make lint` / `make typecheck`, exit **0**, all checks passed / zero errors and warnings. `compile-final2.log.gz`: final-source `python -m compileall -q app`, exit **0**.

### Final remaining gates

- `unit-final2.log.gz`: final complete-guard `uv run pytest -m unit --cov=app --cov-report=json:/private/tmp/p6-task8-unit-coverage.json -q`, exit **0**, 3160 passed / 418 deselected / 325 warnings.
- `focused-resource-final.log.gz`: final `uv run pytest -q tests/unit/agents/test_turn_guard.py tests/unit/agents/test_chat_workflow_sse.py tests/unit/agents/test_task_buffer_replay.py -W error::ResourceWarning`, exit **0**, 41 passed.
- `frontend-final.log.gz`: in agent-web, `npm test -- --maxWorkers=2 --coverage --coverage.reporter=json --coverage.reporter=text-summary --coverage.reportsDirectory=/private/tmp/p6-task8-front-coverage`, exit **0**, 90 files / 899 tests.
- `frontend-type-final.log.gz`, `frontend-build-final.log.gz`: in agent-web, `npm run type-check`, then `npm run build`, both exit **0**. The build retains its emitted annotation/import/chunk-size warnings; no clean-warning claim is made.
- `static-final2.log.gz`: final `uv run python /private/tmp/p6-task8-static.py`, exit **0**. `db-post-final.log.gz`: final PG identity/revision probe, exit **0**.
- `perf-final.log.gz`: `uv run python /private/tmp/p6-task8-perf.py`, exit **0**, standalone after heavy suites. The earlier `perf-after.log.gz` ran during unit coverage and is not a controlled latency comparison.
- `coverage-summary.log.gz`: final coverage union/changed-executable-line script, exit **0**, backend 94.61% and frontend 96.55%.
- `snapshot-final.log.gz`: source hash manifest generator, exit **0**. Raw coverage JSON is persisted as lossless `.json.gz` to keep supporting artifacts compact; summaries and methods stay human-readable.

- `secret-scan-final.log.gz`: exact private DSN/password scan over final decoded artifacts, exit **0**, zero matches (values never printed). Source snapshot contains 65 changed product/test files.

Raw logs are losslessly gzipped after credential redaction; display with `gzip -dc path/to/file.log.gz`. Coverage JSON uses the same `gzip -dc path/to/file.json.gz` command. `raw-log-archive-manifest.json` records encoded/decoded SHA256 and byte sizes; the task artifact manifest does the same for compressed coverage. Packaging exit 0; original terminal whitespace is retained in decoded bytes.

Final decoded-artifact audit exit **0**: 261 existing artifacts scanned, zero private-value matches, all supporting manifest hashes and all 65 source snapshot hashes verified. See `final-artifact-audit.json` and its saved probe. Final staged whitespace check exit **0** after lossless raw-log packaging.

Packaging scope correction before final handoff: pre-existing `exp/*.log` were restored byte-for-byte against Git after a recursive packaging pass included them; only history/task-8 logs remain archived by this task. The archive manifest and reusable packaging probe are limited to those owned directories. No earlier EXP artifact changed.
