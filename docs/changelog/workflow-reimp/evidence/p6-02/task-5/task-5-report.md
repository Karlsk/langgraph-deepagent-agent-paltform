# P6-02 Task 5 implementation report

Scope: **TC-P6-02-05 only**, approved current `workflow-reimp` checkout. Baseline `1c030357231ad08b49d0ce0dfe342e6e6b9fbe52`. Candidate subject: `feat(api): expose temporary node debug endpoints`. The implementation agent did not delegate, create a worktree, implement Task 6 UI/Task 7 PG/snippets, alter completion-status documents, independently review its own candidate, push, merge, deploy, migrate, or clean existing resources. Independent specification/quality review belongs to the controller.

## Implemented behavior and scope decisions

- Added async administrator routes `POST /workflows/{workflow_id}/nodes/{node_key}/debug/prepare` and `POST /workflows/{workflow_id}/nodes/{node_key}/debug`. Their independent `workflows_node_debug_prepare` and `workflows_node_debug` limits default to 20 per minute, with existing deployment overrides. Authentication is the existing async `require_workflow_admin` chain.
- Actual Request bytes are accumulated from `request.stream()` before DTO JSON decoding. The 2,097,152-byte default applies to both routes independently of Content-Length. DTOs remain the Task 1 single source, including full-model wire serialization preserving absent FieldDef defaults versus explicit null. Definitions are not independently dumped at egress.
- Added five positive integer deployment limits: timeout 600 seconds, request/process/result budgets each 2,097,152 bytes, process activation count 1,000. Runtime preparation retains the effective minimum of deployment timeout and draft timeout.
- The async Session-factory DI delegates to `_db_session_factory` in existing `agent_assets_common.py`. This approved shared-file extension borrows its already-initialized host engine; retrieving the factory opens no Session/connection or engine/service. Every request's blocking assembly opens its own fresh Session inside a single threadpool call. `_assemble_node_debug` applies PostgreSQL REPEATABLE READ READ ONLY before fact SELECTs; this task's execution tests use real isolated SQLite transactions, while PG-specific acceptance remains Task 7.
- The same owning fact Session covers assembly, pure `_prepare_node_debug_execution`, and actual root React tool facts. The resolved literal `execution.state['_debug_resolved_inputs']['tools']` goes directly to `_resolved_tool_facts`; it is never fed back into a resolver. The owning Session context exits and releases its transaction/connection before `NodeDebugWorkers.submit`. A private reader closing is never mistaken for caller release.
- The same hash never skips fresh facts. API tests show deletion of the current root and disabling a provider after preparation are independently rejected on execute. Existing old-version/pin/canonical-hash tests run unchanged. No write, commit, catalog enumeration, global registry update or node construction is introduced during fact admission.
- Capabilities come from the host's already-injected registry NodeDeps, copied into a fresh package. Recorder, event sink and workflow runner are explicitly cleared; callbacks are copied, and the existing factories/resolver are retained. The Task 4 host executor installs the request-only memory recorder, formal tracing, local registry, real Runnable and authoritative result projection. No app.main import, global startup, provider/client-catalog initialization or direct BaseNode.execute bypass was added.
- Actual root HTTP URLs also use their already-resolved literal value in the same preexecution worker. Non-mock URLs pass the formal `validate_http_url` before submit; unsafe scheme/host/private-address issues become safe `NODE_POLICY_INVALID` locators with zero recorder/node/HTTP invocation. Formal mock behavior remains unchanged and skips URL network policy, while Task 4 field-shape validation still applies. This host admission is not described as DNS-free: the formal private-network policy may resolve DNS; tests fake DNS under the full outbound guard. Runtime URL policy still runs again, and child future dynamic values remain runtime checks.
- `NodeDebugWorkers` owns only a set of active tasks. Each action runs once via `asyncio.to_thread`; waits are shielded, completion callbacks remove references and consume abandoned task exceptions. There is no lookup/history/result cache. The normal response and business-failure response are single JSON envelopes; business failed/TIMEOUT remains HTTP 200. Postexecution DTO/JSON serialization failure returns a fixed safe HTTP 500 and does not rerun the node.
- Safe 422 projection retains DSL `definition/` prefixes and the existing safe locator strategy, plus fixed DTO binding/context fields. Arbitrary request keys, including all-digit keys, do not become reflected locator segments. Values, raw exception objects and credentials do not appear in validation/503/500 responses.

The controller approved the shared host DI helper after the existing API layering guard rejected direct database-service imports. An intermediate attempt to put the factory into node_debug.py would have initialized DatabaseService on its cold import; the new cold-import regression demonstrated this before the final helper placement. No old layering guard was removed or relaxed. The controller separately approved actual root HTTP security admission using the existing formal validator rather than modifying Task 4's pure adapter. These are the only additional scope decisions.

## Behavioral verification

New HTTP tests exercise real FastAPI routing, actual strict DTO/DSL parsing, isolated SQLModel/SQLite facts, formal Python/LLM/HTTP Runnable paths and final serialization. External sandbox/model behavior alone is replaced with deterministic fakes. Node, recorder, SQL and checked-out-connection observations prove admission failures create no execution, success uses one capability call, and the real connection is returned before node code begins. Failed fact SELECTs also close the owning transaction and return 503.

The tests cover 401/403/429/404/413/422/503, separate 20-request rate buckets, identity/version/hash/unpinned/missing input/provider/Python policy errors, literal React samples that resemble expressions, both request paths, absent/false length headers, two chunks totaling exactly 129 bytes against 128, and UTF-8 byte counts at 127/128/129. They exercise success, business failure, real soft timeout, oversized/nonfinite output omission, safe delivery serialization failure and no repeat execution.

Real ASGI invocation tests use two `http.request` receive frames, queue `http.disconnect` after the real sandbox thread starts, and close the send side with OSError on response delivery. The endpoint need not poll the queued disconnect; the actual ASGI send failure establishes failed delivery. A second transport variant cancels the ASGI request task while the actual thread is blocked. In both success and failure variants: exactly one start, active count remains one while blocked, actual thread finishes after release, and the active set becomes empty. A direct shield test additionally covers an action raising outside the business-result adapter. No browser AbortController mock or waiter-completion surrogate is used.

Inherited audit/event port traps remain untouched during real API execution; the injected global registry definition/version/compiled maps stay empty. Successful fact SQL is SELECT-only. These offline port/transaction tests are not represented as the real PostgreSQL no-write acceptance reserved for Task 7.

## RED/GREEN, failures, and final gate labels

All entries have full stdout/stderr and exact argv/cwd/env/source records in the matching `.log` and `.command.json`, indexed by the Task 5 append-only entries in `../commands.md`.

- `guard-smoke` and `sdk-guard`: exit 0 before app/test imports. Restored actual tokenizer bootstrap plus DNS/socket/connect_ex/HTTP SDK/psycopg/native/pool/inherited Python subprocess denial was verified with P6_ALLOW_PG=0. No real LLM, external network or PG connection and no dependency download occurred.
- `red-api-lifecycle`: 32 failed, 9 skipped, 9 warnings. Missing routes/config caused genuine failures, but unmarked coroutine tests were skipped. `red-api-lifecycle-async`: collection exit 2 because this project has no registered pytest-asyncio marker. Both are preserved as harness history, not sufficient async RED evidence. Corrected `red-api-lifecycle-anyio`: **41 failed**, no skips, covering missing endpoints, byte reader, configuration and worker lifetime. `green-initial`: 41 passed.
- `focused-expanded`: 55 passed/1 failed. The failure expected a numeric tools locator where the existing safe DSL strategy intentionally emits `*`; the assertion was corrected to the established safe policy, without changing the shared locator implementation.
- `red-safe-numeric-locator`: 2 failed before tightening the new DTO locator logic; subsequent final checks pass both cases. This is a genuine new admission projection defect and RED/GREEN correction.
- `lint-initial`: exit 2, 28 reported issues (docstrings, one unused import, fixture import naming, fake-password literals). These were repaired locally. `typecheck-initial` passed its earlier snapshot.
- `focused-final`: 606 passed/1 failed/4 warnings; the old API layering guard caught a direct database-service import. The approved final solution uses the existing common DI module. The guard was not modified.
- `unit-final`: 3579 passed/418 deselected/324 warnings on the earlier database-import snapshot. This is historical evidence only and is superseded by `unit-final-2`.
- `red-url-and-cold-import`: 5 failed and 4 teardown assertions. Four actual URL cases incorrectly created recorders/returned runtime failure, and the cold import initialized database infrastructure. Teardown assertions independently exposed those recorder creations. `green-url-and-cold-import`: 262 passed, including the original API layering regression.
- `focused-final-2`: 818 passed/1 failed/4 warnings; new explicit HTTP mock fixture incorrectly supplied dict values instead of the formal JSON-string map. `focused-final-3`: 818 passed/1 failed/4 warnings; the corrected string fixture still used GET while the formal default is POST. Neither is a production defect; both raw failures remain. `mock-http-fixture-check` then passed the corrected fixed POST fixture before final broad checks.

**Final same-product/test-source gates** (all exit 0, no source changes during these commands):

| Label | Actual result |
| --- | --- |
| `unit-final-2` | 3588 passed, 418 deselected, 329 warnings; full `pytest -m unit -q --cov=app` |
| `focused-final-4` | 819 passed, 4 warnings; debug/worker + actual API/auth/tasks/chat/SSE/publish/validation/common-host DI compatibility |
| `lint-final-2` | `make lint` / Ruff passed |
| `typecheck-final` | `make typecheck` / Pyright 0 errors, 0 warnings |
| `compile-final` | `python -m compileall -q app` passed |
| `source-coverage-audit` | Exact new statement denominator passes; 11 frozen files byte-identical and all preexisting signatures unchanged |
| `environment-final` | Actual safe environment and installed versions recorded |

The full unit warnings include unclosed SQLite connection ResourceWarnings attributed throughout the existing broad suite and dependency deprecations; their exact text and attribution are retained in `unit-final-2.log`, without asserting every warning has been causally classified. Final focused warnings are four formal React `create_react_agent` deprecations. No warnings were globally filtered or rewritten into success. Earlier formatter commands truthfully record their expected source mutations; verification commands have empty source-change arrays.

## Coverage and source integrity

Coverage is **statements/lines, not functions or branches**. Newly executable changed lines are the intersection of baseline-to-final inserted/replaced lines and coverage.py's executed/missing statement sets. New statement coverage is **139/142 = 97.8873239437%**. Whole-app statement coverage under the full unit suite is **13694/15336 = 89.2931664058%**. `source-coverage-audit.json` lists every new executable/covered/missing line and exact file denominators.

| Product file | Covered/new executable | Missing new lines |
| --- | --- | --- |
| `app/api/v1/agent_assets_common.py` | 4/4 | [] |
| `app/core/config.py` | 14/14 | [] |
| `app/services/workflow/node_debug.py` | 16/16 | [] |
| `app/workflow/api.py` | 105/108 | [1475, 1660, 1672] |

The three unexecuted new lines are defensive missing-dependency/invariant branches; no failure or requirement is hidden by counting nonexecutable prose. Raw artifacts remain unmodified:

- `unit-final-2-coverage.json` SHA-256: `df18e9354c1a0b2cd79d73d0d2de04db41566e7ee4049c3f8210b713553092b4`
- `unit-final-2.coverage` SHA-256: `bf355cf067dd0850f0bc4ec2695fb09c485cc5297ba40dd77ecdde20c5fbc4fc`

Every validation command saves full subject/app/test source, selected installed dependency source, runner source and actual environment/guard bytes **before execution**, addressed by SHA-256 in `source-snapshots/`. `.command.json` records byte length, source path, content-addressed snapshot, actual argv/cwd/baseline/environment, timestamps, exit code and changed source list. The runner captures actual wrapper/guard bytes as well as their hashes. The final source audit cross-checks final product files against the `unit-final-2` before-command manifest. `evidence-integrity.json` and `owned-files.txt` provide final durable snapshot/log verification and exact owned paths.

| Product/test path | Final SHA-256 |
| --- | --- |
| `app/api/v1/agent_assets_common.py` | `b1ed750755d09d2c4be0111f2c55cf1b8d3fa76874be2a70e89e69666b2a165c` |
| `app/core/config.py` | `1d187c47e9ea98444393c6810dadd7adff1dcb6ff588e415ea89c4e4fe851182` |
| `app/services/workflow/node_debug.py` | `2b98263aef8d57e8e85ae96ba331a6bba68c408f285b38af9999cc339ed82ddb` |
| `app/workflow/api.py` | `6271c884171a3571f3e6cfdf1070d3b99cd7d6856bb4d4346bbe621cd9c37088` |
| `tests/unit/workflow/test_api_node_debug.py` | `9ca89fcb0a37194ef5c0ad5fed13d10f0749f30a8996ffbfb990ae4e8cb7b019` |
| `tests/unit/workflow/test_node_debug_lifecycle.py` | `23a8d45ff5476fe50e762ffd9696bdf9a5664241783dced1dc1fc1852276622f` |

## Installed environment and limits

`environment-final.log` records Python 3.13.11; langgraph 1.2.11, langchain 1.3.15, langchain-core 1.5.4, langfuse 3.9.1, FastAPI 0.121.0, Starlette 0.46.1, slowapi 0.1.9, pydantic 2.11.1, SQLAlchemy 2.0.40, SQLModel 0.0.38, httpx 0.28.1, anyio 4.9.0, pytest 8.3.5, pytest-cov 7.1.0, coverage 7.15.2, tenacity 9.1.2. Exact commands use `P6_ALLOW_PG=0 bash /private/tmp/p6-02-env.sh`; APP_ENV=test, LANGFUSE_TRACING_ENABLED=false, UV_NO_SYNC=1, UV_OFFLINE=1, isolated UV cache and the existing genuine cached cl100k_base tokenizer are recorded. Wrapper/guard text and SHA snapshots are durable; no private PG credentials were read or printed.

No real PG acceptance, UI verification, production latency/SLO, real remote reachability or live Langfuse platform visibility is claimed. Full PG no-write proof and frontend integration remain their assigned Tasks 7 and 6. Offline ASGI/thread lifetime and capacity boundaries provide Task 5 evidence, not an OS-level worker kill/recovery promise. Process exit has no recovery guarantee. The formal private-network policy may use DNS at deployment time and must still guard the actual later HTTP call.

## Owned delivery and handoff

Owned product/test files are exactly the six paths in the SHA table. The only shared-file extension is `app/api/v1/agent_assets_common.py`'s small private factory accessor; existing `get_db_session` and its consumers are unchanged. Additional owned paths are this report, Task 5 evidence files enumerated in `owned-files.txt`, the ignored local companion `.superpowers/sdd/2026-10-02-workflow-p6-02-single-node-debug/task-5-report.md`, and Task 5-only appended command index entries. The local companion is written but the repository's existing ignore policy remains intact; the durable report is committed.

Task 5 implementation and required local gates are ready for the controller's independent specification and quality reviews. No independent-review conclusion or overall P6 completion status is asserted here. No unresolved Task 5 implementation blocker was found. Known nonblocking warnings and the explicitly deferred PG/UI/platform boundaries remain visible above.


### Final staging hygiene observation

`staged-whitespace` records `git diff --cached --check` exit 2: original pytest/Rich logs and unchanged installed-dependency source snapshots contain trailing whitespace. These are deliberately preserved byte-for-byte as evidence; trimming them would falsify the saved source/log hashes. `staged-source-whitespace` checks exactly the six product/test files and exits 0. This is an evidence-format hygiene exception, not a product lint/type/test failure. `package-final-2` refreshes durable command/log integrity and the exact owned-file inventory after this observation; no product or test source changed and no passed product gate was rerun.
