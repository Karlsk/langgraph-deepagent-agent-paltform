# Task 3 implementation report

Status: DONE_WITH_CONCERNS (required gates green; one auxiliary collection failure documented below).

Base: `c94d8367faa22aa33ca7f0b833e042fab562e437` on `workflow-reimp`.
Head: `e6c6a1a8e713aed3aed5bd347837c200da18fe40`.
Local commit completed; `git status --short` is empty. Full commit output: `task-3-commit.log`.
Commit subject: `feat(workflow): audit registry and nested execution`.

## Delivered behavior

- Registry builds RunContext from the actual resolved definition before initial state creation. After initial-state validation/defaults, it captures a detached normalized input dictionary, binds the run context, and replaces only sys.run_id/sys.trace_id (preserving sys.started_at). Generated root trace IDs propagate to children; each child gets a fresh run ID and its own mapped/normalized inputs.
- Exact selected definition is serialized engine-locally using yaml.safe_dump(model_dump(mode="json")); no host store import/refetch. Version, complete snapshot, execution result and API node_count retain the selected definition through concurrent replacement. No run execution lock added; existing _meta_lock remains the registration/compile-map boundary.
- Each ordinary DSL BaseNode invocation binds invocation-private NodeMeta and calls start_node/finish_node in the same LangGraph worker context. Output-contract errors remain inside the audited boundary. Declared DSL inputs are bound privately at compilation and resolved through resolve_value; custom BaseNode implementations need no public .inputs attribute.
- All four recorder methods are best effort. Exceptions cannot turn a successful business run into a failure. Error diagnostics include action/type and original traceback file/line/function locations without exception payloads, SQL parameters or local variables.
- Before child invocation, registry records child run ID on the parent invocation's NodeMeta. Child success, returned failed RunResult and raised missing-definition failure all preserve that reference. No prefixed flattening of child execution_logs was restored.
- API creates RunContext(created_by=...) and passes it through the host bridge. The legacy _persist_workflow_run and its call (plus its unused truncation helper) are removed in this same commit. app.main injects a single DbRunRecorder with a fresh Session factory; no request Session is captured by the process registry. API persistence fixtures now inject a real adapter.
- Frozen RunRecorder, RunContext, NodeMeta, BaseNode and registry public signatures are unchanged. Existing bridge result shape remains RunResult; optional keyword run_ctx is added for Tasks 4/5 host callers.

Initial-state failure policy: frozen step 2 failure occurs before step 3, so there is no start_run or finish_run and no fabricated successful/running audit row. The returned RunResult is failed. Node/business failures after start close the existing run normally. The former baseline test that used missing required input while asserting finish_run now uses an actual node output-contract failure; a separate strict test covers no-start input rejection.

## Files

Production: app/workflow/_audit.py (new), app/workflow/registry.py, app/workflow/nodes/base.py, app/workflow/graph_builder.py, app/services/agents/workflow_bridge.py, app/workflow/api.py, app/main.py.

Tests: tests/unit/workflow/test_registry_recorder.py (new), test_registry_concurrency.py (new), test_registry.py, test_api.py; tests/integration/workflow/test_p3_registry_audit.py (new).

## Private interfaces for downstream tasks

- `app.workflow._audit._RUN_CONTEXT: ContextVar[RunContext | None]`: registry binds the normalized selected run context during start/invoke; reset in finally. Registry reimports the same object for existing private callers. Task 5 may read it while executing a node. It is not bound during finish_run (the result/run_id are already explicit there).
- `app.workflow._audit._NODE_META: ContextVar[NodeMeta | None]`: one new mutable NodeMeta per ordinary BaseNode invocation; set before recorder/node work and reset after finish_node in finally. Task 5 callbacks may enrich span_id/tokens on the active instance. Child node invocations get separate instances; the parent's instance is restored after each child. Do not expose it through VarPool or catalog.
- `app.workflow._audit._record_best_effort(action: Callable[..., None], *args: Any) -> None`: best-effort wrapper for the four frozen void port calls. Reports safe diagnostics via `_log_failure`; no returned row IDs and no host dependencies.
- `BaseNode._audit_inputs: dict[str, Any]`: private static copy of the DSL node's declared inputs, bound by GraphBuilder immediately after create_node. Not a public interface requirement; subworkflow mapping remains independently captured by the child RunContext.
- `app.services.agents.workflow_bridge._execute_current_workflow_details(session, registry, workflow_id, payload, *, run_ctx=None) -> tuple[RunResult, WorkflowDefinition]`: same reachable-tree DB refresh/selection as before, plus returns the selected root definition for response metadata. `_execute_current_workflow(...) -> RunResult` and `execute_host_workflow(workflow_id, payload, *, run_ctx=None) -> RunResult` forward optional run_ctx without changing result shape. Task 4 can pass chat/session identity here and should update its two-argument test fake as previously noted.
- Task 7: LoopNode overrides build_runnable, so logical cursor activation auditing remains intentionally yours. Ordinary serial/parallel body BaseNode executions already use this invocation wrapper and private metadata. Synthetic completion barriers do not use it. A logical loop still needs a run-local activation handle across ticks; do not assume a ContextVar stack survives separate cursor tasks. DB row IDs stay owned by the adapter.

## Verification commands and outputs

All commands source `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/test-env.sh` first (APP_ENV=test, offline/cache settings and LANGFUSE_TRACING_ENABLED=false). No real LLM/external service calls. PostgreSQL commands used formal escalation and the existing fixture verifies both URL and live database/user identity before cleanup: only 127.0.0.1:15449/workflow_fix01_test as workflow_test. No migrations or other containers/DBs touched.

Evidence files below are in `.superpowers/sdd/2026-09-25-workflow-p3-audit-run-tree/` and retain complete output.

1. RED exact targeted command:
   `uv run pytest -m unit tests/unit/workflow/test_registry_recorder.py tests/unit/workflow/test_registry_concurrency.py tests/unit/workflow/test_registry_nesting.py tests/unit/workflow/test_api.py -q`
   -> `12 failed, 215 passed in 8.10s` (exit 1), `task-3-red.log`. Missing node calls, unnormalized ctx inputs/identity, recorder exception propagation, no child links, no snapshot, old API writer invocation.
2. Corrected normalized-default fixture RED: the initial fixture mistakenly left locale required=True; fixed to optional/default per existing input semantics. Temporarily restored original HEAD registry/API in a try/finally and ran the normalized-identity test plus new API selected-node-count test. Both failed behaviorally: ctx.input_data empty and API metadata refetched a later definition. `task-3-corrected-red.log`, `2 failed in 1.56s` (exit 1); implementation files restored immediately. No commit was made with both writers.
3. Real PG RED:
   `uv run pytest -m integration tests/integration/workflow/test_p3_registry_audit.py -q`
   -> `2 failed in 0.59s` (exit 1), `task-3-pg-red.log`; expected two actual worker node rows, observed zero, for both success/failure child cases.
4. Host logging processor RED: fake-port capture alone missed the host behavior. Actual caplog showed raw SQL parameter canary because format_exc_info consumes exc_info=False and Logger.exception then rereads the active exception. `task-3-log-boundary-red.log`, `1 failed, 228 passed in 6.72s`. Fixed by logging under a new fixed-message RuntimeError with suppressed chain and separately recorded safe original stack locations. No original exception object is handed to rendering. Strict payload-canary assertion remains.
5. Final targeted GREEN, same command as (1): see `task-3-green.log` (`230 passed in 6.35s`, exit 0).
6. Final real PG GREEN, same command as (3): `2 passed in 0.47s` (exit 0), `task-3-pg-green.log`. Actual registry root/child run rows and node rows all closed; correct child inputs, trace/root/parent identity and failed-child sub_run_id; ContextVar row pairing proven under real LangGraph workers and fresh DB sessions.
7. Full gate: `uv run pytest -m unit` -> `2644 passed, 236 deselected in 53.15s`, exit 0, `task-3-full-unit.log`.
8. `make lint` -> `All checks passed!`, exit 0, `task-3-lint.log`.
9. `make typecheck` -> `0 errors, 0 warnings, 0 informations`, exit 0, `task-3-typecheck.log`.
10. `git diff --check` -> no output, exit 0.

Initial full-gate failure output is retained in `task-3-full-unit-first.log`: 2641 passed, three failures. Root causes were (a) old pre-start finish assertion described above, (b) CLI/logging tests intentionally reset global structlog configuration so the new caplog test was using stderr rather than the host pipeline, (c) new fixture used nonexistent FieldType.dict instead of FieldType.object. The logging regression now locally binds the actual host processors and stdlib logger using monkeypatch; no global logging changes and no weakening of secret checks. Final full suite is green.

## Auxiliary coverage result and concern

Command: `uv run pytest -m unit tests/unit/workflow --cov=app.workflow._audit --cov=app.workflow.registry --cov=app.workflow.nodes.base --cov-report=term-missing`.

Output in `task-3-workflow-coverage.log`: audit 100% (19/19 statements), BaseNode 98% (121/124), registry 99% (228/230), combined 99%. This **auxiliary command exited 1**, with 1693 passed and one failure: `tests/unit/workflow/test_server_bootstrap.py::test_main_lifespan_bootstraps_db_in_worker`, importing deepagents -> mcp -> Pydantic RootModel, `KeyError: 'pydantic.root_model'`. The exact same startup test passed independently (`task-3-bootstrap-isolated.log`, `1 passed in 3.01s`) and in the final required full unit suite. Source search found no direct sys.modules/RootModel manipulation in workflow code/tests. Cause and baseline provenance are not established; do not call it pre-existing or claim the auxiliary suite passed. No broad rerun or unrelated dependency fix was attempted.

## Self-review / bounded deferrals

- Ordinary DSL nodes, nesting, identity, selected snapshots and atomic writer switch implemented. Root/child PG evidence is real, not merely fake-recorder calls.
- Existing _meta_lock boundaries and no-run-lock behavior preserved; overlapping executions plus rebuild tested with barriers.
- Engine-local imports only for new engine module; no app.core/app.services/host store dependency added to engine internals. app/workflow/api.py remains its existing authorized composition/integration exception.
- NodeMeta remains private; regression proves span/tokens reach audit while public nodes.<key>.meta exposes only finished_at.
- Full YAML is serialized from resolved definition object, not resolved secret values or a later DB fetch; host adapter remains responsible for sanitizing persisted runtime/snapshot payloads.
- Synthetic loop logical lifecycle/iteration handling is Task 7; real SDK callbacks are Task 5; chat identity is Task 4. No completion claim for those downstream tasks.
- No push, merge, deployment, branch/worktree change, dependency change or schema change. Independent review is controller-owned after this report.
