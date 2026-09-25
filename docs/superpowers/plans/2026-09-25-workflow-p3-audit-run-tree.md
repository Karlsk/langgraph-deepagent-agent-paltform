# P3 Run Tree Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` task by task. The already approved method is sequential implementer subagents and fresh independent review after each task, on the current `workflow-reimp` branch. Do not ask to choose an execution method again. Status: completed and verified on 2026-09-25 at source 963faa4; acceptance evidence in docs/changelog/workflow-reimp/p3-acceptance.md. Continue the current-branch sequential subagent method.

**Goal:** Persist coherent run and node trees for API, nested workflow, and each chat turn; expose authorized queries and real Langfuse correlation while preserving business execution when audit storage fails.

**Architecture:** The engine retains only the frozen synchronous `RunRecorder` port. A host adapter opens its own short-lived SQLModel `Session` for every audit operation and pairs concurrent node starts/finishes without shared request sessions. The registry owns run identity and lifecycle; node wrappers own per-invocation audit, and the API reads the resulting tree under one session-ownership filter.

**Tech Stack:** Python, LangGraph/LangChain 1.x, SQLModel/SQLAlchemy, Alembic, FastAPI/slowapi, Langfuse SDK, pytest/pytest-cov, PostgreSQL.

**Spec:** `docs/changelog/workflow-reimp/spec-p3-audit-run-tree.md`; higher authority: `docs/changelog/workflow-reimp/CONTRACT-v2.md` §§1, 4.11–4.12, 4.16–4.17, 7. The agreed decisions and passing baseline are recorded in `docs/changelog/workflow-reimp/p3-preflight.md`. Read the reconciled CONTRACT v2.4.0 and spec before each implementation task.

## Global Constraints

- Scope is TC-P3-01..09 after P1+P2/Fix-01. No new node types, P4/P5/P6/P8 behavior, new run-level meta, or destructive audit schema changes. Retain existing `workflow_runs`/`workflow_node_runs` data. Add only `workflow_node_runs.meta JSON NOT NULL DEFAULT '{}'` by additive migration.
- Frozen `RunRecorder` signatures are `start_run(ctx: RunContext) -> None`, `finish_run(run_id: str, result: RunResult) -> None`, `start_node(run_id: str, node_key: str, node_type: str, inputs: dict) -> None`, `finish_node(run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta) -> None`. Do not widen these to return IDs. `RunResult` and registry public signatures remain CONTRACT §4.11.
- `RunContext.input_data` and `NodeMeta.meta` use `field(default_factory=dict)`. Each root/child/chat run has its own actual, detached inputs. The host redacts/truncates runtime audit payloads: inputs, outputs, error text, node meta, and legacy execution logs. Preserve the complete selected DSL snapshot, including legitimate secrets.*.env reference mappings; never resolve environment secret values into it or truncate its schema/code as a runtime output. Mask any prohibited credential values defensively without blanking the entire secrets reference section. Loop warning shape is exactly `{"warnings": ["loop_max_iterations_hit"]}` on its node row. Do not place P8 `dispatch_max_cycles_hit` on a run row.
- `start_run` and `start_node` persist `status="running"`; `finish_*` updates that same row to `success`/`failed`. A process death can leave a running row. A recorder failure is best effort: log a lowercase underscore structlog event with `logger.exception`, never fail or change the business result.
- Same `(run_id,node_key)` may overlap (Send/fan-out). Match each finish to its own start via invocation-local immutable `ContextVar` stack of persisted node row IDs or an equally proven per-invocation mechanism. A logical loop can span multiple cursor ticks; it needs a private run-local activation handle rather than assuming a `ContextVar` stack survives across ticks. No `UPDATE WHERE run_id=... AND node_key=...` broadcast. Every recorder DB action opens its own `Session`; request `Session` must never cross worker or parallel-node boundaries.
- `sys.run_id`, `sys.trace_id`, `RunContext`, `RunResult`, and persisted row must agree. Child inherits root `trace_id` and gets a fresh `run_id`; definition snapshot is the complete YAML of the actual selected/pinned definition. Keep `execution_logs` during migration, without nested `sub_x/` prefix flattening.
- Admin means `settings.WORKFLOW_ADMIN_USERNAMES`; ordinary users see only runs of their own session and descendants. Apply the same predicate to workflow list, root tree, detail, and global session query. Non-session run access remains current behavior. Unknown and unauthorized detail/tree must return nonrevealing 404. The old flat list remains for one version cycle and always sends a deprecation hint; send `Sunset` only when a deployment date is configured.
- Langfuse uses the actual SDK and offline exporter with fake LLM in automated acceptance. Live Langfuse platform visibility is a separate environment integration item. `EXP-CALLBACK` is CLOSED with evidence in `docs/changelog/workflow-reimp/p3-callback-exploration.md` and `docs/changelog/workflow-reimp/evidence/p3-callback/`; Task 5 consumes that recipe and still needs production TDD and SDK-version fallback tests.
- P3 audits normal, subworkflow, serial/parallel loop, fan-out, and ordinary cycle node executions. Precise dispatch iteration count and `max_cycles` business warning are P8 and excluded from P3 completion. Debug TTL defaults to 7 days; do not change release retention. Never delete a tree with a `running` root or descendant; transactionally pre-check for release descendants. No scheduler exists at present: expose/document a host cleanup function and guarded manual SQL, with no new background thread/framework.
- Follow `AGENTS.md`: top-level imports; structured lowercase events; `logger.exception` on exceptions; all API routes rate limited and DI-backed; async route DB blocking work in threadpool; no real network/LLM in automated tests. Mark each new unit module `pytestmark = pytest.mark.unit` and each integration module `pytestmark = pytest.mark.integration` so the exact commands below collect them. Per task, RED then GREEN then `uv run pytest -m unit`, `make lint`, `make typecheck`, then conventional commit and fresh independent review before next task. The preflight already records 2,615 passing baseline unit tests plus passing lint/typecheck; do not rerun the baseline as a separate preliminary exercise. Use the project’s offline/cache flags if required by the executor environment.
- Never run migrations/tests against ambient development or production DB. All P3 integration and migration tests must use a separately provisioned disposable PostgreSQL named `workflow_fix01_test` behind `WORKFLOW_TEST_DATABASE_URL`; verify the URL/engine target before any destructive fixture or migration.

## File map and task order

Before Task 1, provision the disposable PostgreSQL and verify its exact host/port/database/user
and `SELECT current_database()` before migrations or cleanup. Use the existing guarded
`127.0.0.1:15449/workflow_fix01_test` test profile with user `workflow_test`, isolated tmpfs storage
and no host data mounts; do not reuse any pre-existing container merely by its name.
Bind Alembic explicitly to that verified engine/URL. A database name check alone is insufficient.
Preserve the preflight snapshot and baseline in `p3-preflight.md`; fresh per-task tests remain mandatory.

1. Contract data and additive migration — `app/workflow/ports.py`, `app/models/workflow_run.py`, one new Alembic revision, migration/port tests. Produces detached audit metadata and preserved schema.
2. DB recorder — new `app/services/workflow/db_run_recorder.py` (and package `__init__.py` if absent), integration/unit tests. Produces a host `RunRecorder` with independent sessions, sanitization, running rows, and safe same-key pairing.
3. Registry and node lifecycle — `app/workflow/registry.py`, `app/workflow/nodes/base.py`, `app/workflow/graph_builder.py`, `app/workflow/nodes/subworkflow_node.py`, `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/main.py`, focused unit tests. Produces one coherent run identity, nested lineage, node row hooks, best-effort calls, safe concurrency, and the atomic removal of the API duplicate write.
4. Chat turn integration — `app/services/agents/chatflow_graph.py`, `app/services/agents/workflow_bridge.py`, `app/services/agents/runtime.py`, focused unit tests and `tests/integration/workflow/test_p3_chat_audit.py`. Produces one `RunContext(trigger="chat", mode="release", session_id=...)` per turn.
5. LLM/Langfuse — `app/workflow/nodes/llm_node.py`, host composition root/observability adapter as proven by EXP-CALLBACK, callback/offline-exporter tests. Produces genuine SDK trace/span and token correlation.
6. Runs API/authorization — `app/workflow/api.py`, `app/core/config.py`, route tests. Produces tree, global session query, detail nodes, deprecation hint/optional Sunset header and one shared ownership predicate.
7. Loop/Send/fan-out audit — `app/workflow/nodes/loop_node.py`, `app/workflow/graph_builder.py` only where needed, node audit tests and PostgreSQL integration. Produces correct repeated rows/iteration index and loop max warning.
8. Retention — `app/services/workflow/run_retention.py`, `app/core/config.py`, operational documentation and tests. Produces guarded debug cleanup only.

| Original TC | Implementation tasks | Required acceptance evidence |
| --- | --- | --- |
| TC-P3-01 | 1, 2 | Additive migration preserves rows; run/node writes, redaction and concurrency |
| TC-P3-02 | 3, 7 | API and nested run trees, partial failures, best-effort recorder |
| TC-P3-03 | 4 | Each chat turn persists through the real host bridge on isolated PostgreSQL |
| TC-P3-04 | 3, 5 | Root/child/sys/DB/SDK trace identity equality |
| TC-P3-05 | 5 | Genuine SDK offline exporter span/token correlation, retry/error isolation |
| TC-P3-06 | 6 | List/tree/detail/session authorization and old API compatibility |
| TC-P3-07 | 3 | Concurrent execution overlaps; definition updates preserve active snapshots |
| TC-P3-08 | 7 | Serial/Send/fan-out rows, logical loop lifecycle, bounded-loop warning; P8 excluded |
| TC-P3-09 | 8 | Seven-day debug TTL, preview/apply SQL and running/release safeguards |

This order places Task 5 after the now-closed EXP-CALLBACK gate. Each task gets one implementer and one independent reviewer, sequentially; each review distinguishes contract compliance and code quality, checks relevant earlier interfaces, and any fix is reviewed before moving on. No duplicate whole-branch reviews until all task gates pass.

## Review Focus

- Recorder commits `start_node` but fails at `finish_node`: business output remains success and the initial `running` row remains visible; Task 2 tests this.
- Two Send workers finish the same node key in reverse order: each output/error and iteration index attach to its own row; Task 2 and Task 7 test this.
- A user guesses another session’s child `run_id` or `root_run_id`: all query shapes yield the same nonrevealing denial; Task 6 tests this.
- A definition is updated while an old run remains active: snapshot/version reflect the definition actually executed; Task 3 tests this.
- Callback export lags or fails: the real SDK IDs recorded for the node remain internally consistent and business run succeeds; Task 5 tests this offline.

---

### Task 1: Detached contract data and additive node meta (TC-P3-01/08 foundation)

**Files:** Modify `app/workflow/ports.py`, `app/models/workflow_run.py`; create `alembic/versions/u7c3a9e4b2d1_workflow_node_run_meta.py` (revision `u7c3a9e4b2d1`, checked unused in the present tree); test `tests/unit/workflow/test_ports_p3.py`, `tests/unit/db/test_workflow_db_migration.py`, `tests/integration/workflow/test_p3_meta_migration.py`.

**Interfaces:** Consumes existing `RunContext`, `NodeMeta`, `WorkflowNodeRunAsset`; produces `RunContext.input_data: dict[str, Any]`, `NodeMeta.meta: dict[str, Any]`, `WorkflowNodeRunAsset.meta: dict[str, Any]`. Keep all other frozen fields/signatures untouched. Revision's `down_revision` is the actual current Alembic head determined at implementation, not a guessed ID.

- [x] Write RED dataclass tests: two instances get distinct mutable dicts; mutating `NodeMeta.meta` or `RunContext.input_data` in one does not change the other. Assert the protocol signatures via typecheck rather than copying a second protocol.
- [x] Write RED migration integration: in disposable PostgreSQL at prior revision, insert a `workflow_runs` parent and `workflow_node_runs` child with recognizable inputs/outputs/status; upgrade one revision; assert the same IDs/data survive and `meta == {}`; downgrade/upgrade on disposable DB and assert no table drop. Keep migration test isolated from `pg_engine` cleanup logic.
- [x] Verify each focused test fails for the missing field/column. Add `from dataclasses import field` and both `field(default_factory=dict)` fields; add model JSON column with nonnullable default `{}`; create `op.add_column("workflow_node_runs", sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"))` and downgrade `op.drop_column` only for this new column. Use the database’s existing JSON convention; no extra index or data rewrite.
- [x] Rerun focused tests and inspect `alembic upgrade` SQL/actual data on disposable DB. Run `uv run pytest -m unit`, `make lint`, `make typecheck`. Commit `feat(workflow): add node audit metadata column` and obtain independent task review.

Concrete RED/GREEN shape (the migration integration test uses `WORKFLOW_TEST_DATABASE_URL`, never the ambient URL):

```python
def test_p3_metadata_instances_are_isolated() -> None:
    first, second = NodeMeta(), NodeMeta()
    first.meta["warnings"] = ["loop_max_iterations_hit"]
    assert second.meta == {}
    left = RunContext(run_id="left", workflow_id="wf")
    right = RunContext(run_id="right", workflow_id="wf")
    left.input_data["token"] = "private"
    assert right.input_data == {}

# ports.py: from dataclasses import dataclass, field
# RunContext.input_data: dict[str, Any] = field(default_factory=dict)
# NodeMeta.meta: dict[str, Any] = field(default_factory=dict)
# model: meta: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
# migration: op.add_column("workflow_node_runs", sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"))
```

Run `uv run pytest -m unit tests/unit/workflow/test_ports_p3.py -q` to observe RED then GREEN; with verified `WORKFLOW_TEST_DATABASE_URL`, run `uv run pytest -m integration tests/integration/workflow/test_p3_meta_migration.py -q` for the actual migration, followed by the task-wide gates above.

### Task 2: Host DB RunRecorder with running rows and safe pairing (TC-P3-01)

**Files:** Create `app/services/workflow/db_run_recorder.py` and package file if needed; test `tests/unit/workflow/test_db_run_recorder.py`, `tests/integration/workflow/test_run_recorder.py`. Reuse `app/workflow/logging_conf.py:redact` for secret filtering.

**Interfaces:** Consumes frozen `RunRecorder`, `RunContext`, `NodeMeta`, `RunResult`, `WorkflowRun`, `WorkflowNodeRunAsset`, and a host SQLModel session factory callable. Produces `DbRunRecorder` implementing exactly four frozen methods. Constructor/session factory is host-private; no new engine port. Each method creates, commits/rolls back, and closes its own `Session`.

- [x] RED integration: `start_run(ctx)` inserts one `running` row containing all ctx fields and sanitized `ctx.input_data`; `finish_run` updates that exact row to success/failed with output, error, duration, node_count and serialized legacy execution logs. Insert a child with different input and assert no parent input leakage. Verify node `running` → success/failed and `meta`, attempt, iteration, sub_run, span and tokens persisted. Test 500-character per-key input and 10,000-character output caps plus Authorization/password redaction, including nested values and malformed/non-JSON-serializable data. Put distinct canary secrets in inputs, outputs, error text, node meta, definition YAML and execution logs; assert none appears in any persisted column or structured log while nonsecret YAML fields remain complete.
- [x] RED concurrency unit/integration: start the same key twice in isolated execution contexts and finish in reverse order; assert two distinct row IDs and exact outputs/status/iteration pairings. Verify simultaneous recorder operations never share a `Session` object. For a simulated commit failure after start, assert a `running` row remains and the method raises to its best-effort caller (Task 3); do not silently substitute a fabricated success row.
- [x] Implement the host adapter. A private immutable `ContextVar` tuple stack can hold `(run_id,node_key,row_id)` for each invocation; set/reset around invocation at Task 3's node boundary, and carry row identity across the sync start/finish calls. If the current LangGraph worker propagation makes this impossible, stop this task and use a proven per-invocation alternative without changing frozen port signatures. Do not use an in-memory global dict keyed only by `(run_id,node_key)`. Use independent DB transactions and `logger.exception("workflow_audit_write_failed", ...)` at engine caller boundary.
- [x] GREEN focused tests, then `uv run pytest -m unit`, `make lint`, `make typecheck`. Commit `feat(workflow): persist run and node audit rows`; independent review checks matching under Send and data preservation.

Write the first DB assertions and implement the four methods with this row transition; all shown fields exist in the current models or Task 1's additive field:

```python
ctx = RunContext(run_id="r1", workflow_id="wf", root_run_id="r1", input_data={"password": "secret"})
recorder.start_run(ctx)
with Session(pg_engine) as check:
    row = check.exec(select(WorkflowRun).where(WorkflowRun.run_id == "r1")).one()
    assert row.status == "running"
    assert row.input_data["password"] == "***REDACTED***"
recorder.start_node("r1", "llm", "llm", {"Authorization": "Bearer secret"})
recorder.finish_node("r1", "llm", {"response": "ok"}, None, NodeMeta(tokens={"in": 2, "out": 3, "total": 5}))
with Session(pg_engine) as check:
    node = check.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == "r1")).one()
    assert node.status == "success" and node.tokens == {"in": 2, "out": 3, "total": 5}
```

Implementation skeleton: `start_run` inserts `WorkflowRun(status="running", input_data=redact(ctx.input_data, max_len=500), ...)` in `with self._session_factory() as session: ... session.commit()`. Preserve the complete selected YAML including valid secrets.*.env mappings; sanitize credential values without applying the generic secret-key filter to the entire reference section; redact output/error/meta/logs at their write boundary as well. `start_node` inserts a `WorkflowNodeRunAsset(status="running", ...)`, refreshes its ID, then pushes `(run_id,node_key,row.id)` onto a `ContextVar` tuple. `finish_node` reads the top matching row ID, updates only `session.get(WorkflowNodeRunAsset, row_id)`, commits, and pops in `finally`; `finish_run` selects by unique run ID and updates the same row. Run `uv run pytest -m unit tests/unit/workflow/test_db_run_recorder.py -q`, then the verified-DB `uv run pytest -m integration tests/integration/workflow/test_run_recorder.py -q`, then task-wide gates.

### Task 3: Registry lifecycle, identity, nested runs and API duplicate-write preparation (TC-P3-02/04/07)

**Files:** Modify `app/workflow/registry.py`, `app/workflow/nodes/base.py`, `app/workflow/graph_builder.py`, `app/workflow/nodes/subworkflow_node.py`, `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/main.py` as required by actual wiring. Test `tests/unit/workflow/test_registry_recorder.py`, `tests/unit/workflow/test_registry_concurrency.py`, `tests/unit/workflow/test_registry_nesting.py`, `tests/unit/workflow/test_graph_builder.py`, `tests/unit/workflow/test_api.py`.

**Interfaces:** Consumes Task 2 `DbRunRecorder` and frozen `RunRecorder`/`RunContext`/`NodeMeta`. Produces `WorkflowRegistry.execute_workflow(workflow_id, payload, *, version=None, run_ctx=None) -> RunResult` unchanged and `_run_nested` three-key envelope unchanged. A private node invocation helper scopes row pairing and safely calls `start_node` before execution and `finish_node` in `finally`; no new public graph contract.

- [x] RED fake-recorder tests: root starts once/finishes once; every executed DSL node has one paired start/finish, failure retains already-run node events; fake recorder raising at any of four calls does not alter business output/status. Include `build_initial_state` validation failure: no bogus successful run, and document whether a run start was reached under §4.11 order. Assert actual **normalized** inputs, including DSL defaults, are detached in `RunContext.input_data`, `sys.run_id == RunResult.run_id == RunContext.run_id`, and `sys.trace_id == RunContext.trace_id`; `VarPool` can resolve `sys.trace_id`. RED API test: one execute call produces only the recorder row even when old persistence helper is patched to raise.
- [x] RED nested tests: child `run_id` differs, `root_run_id` and `trace_id` match root, `parent_run_id`/`parent_node_key` correct, child `input_data` equals its actual payload, and child node rows use child run ID. Parent subworkflow node `NodeMeta.sub_run_id` points to child, including when the child raises or returns failure; capture lineage before invoking the child so its failure cannot erase the link. Preserve the already removed `_merge_inner_logs` prefix behavior and assert legacy `execution_logs` remains available without prefixed node names. Assert selected definition's full YAML and version stay pinned through a concurrent save/rebuild; use the existing definition snapshot renderer or equivalent engine-local YAML serialization without importing host store from engine.
- [x] RED concurrency: two runs of the same workflow overlap without a per-workflow execution lock; registration/update remains atomic under `_meta_lock`; callback/collector/context tokens reset after success and failure. `recorder=None` CLI execution still works.
- [x] Implement registry context before state creation, then overwrite state `sys` IDs with context IDs while preserving `started_at`; keep frozen six-step order. Use a private helper for best-effort recorder calls that logs `logger.exception` without leaking inputs. Wrap DSL runnable including output-contract failure so `finish_node` sees the error. Invoke recorder around synthetic loop cursor and actual body invocations in Task 7; do not count compile-only completion barriers as DSL nodes. Ensure host composition root injects the adapter once and does not pass the request session to the process registry. **In the same Task 3 commit**, update the API execute route to pass a `RunContext(created_by=...)` and remove `_persist_workflow_run` and its call. This is an atomic writer switch; no intermediate commit has both DB writers active.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit registry and nested execution`; independent reviewer checks frozen signatures, snapshot pinning, no run lock, and no `app.core` import in engine.

Concrete identity/lineage RED assertion and minimal implementation shape:

```python
result = registry.execute_workflow("parent", {"name": "Ada"})
root = fake_recorder.started_runs[0]
assert root.run_id == result.run_id == root.root_run_id
assert root.input_data == {"name": "Ada", "locale": "en"}  # fixture DSL default
assert fake_recorder.started_runs[1].parent_run_id == root.run_id
assert fake_recorder.started_runs[1].trace_id == root.trace_id
assert fake_recorder.started_runs[1].input_data == {"child_name": "Ada"}

# registry, after build_initial_state and before recorder.start_run:
ctx = replace(ctx, input_data=deepcopy(initial["input"]), trace_id=ctx.trace_id or uuid.uuid4().hex)
initial["sys"]["run_id"] = ctx.run_id
initial["sys"]["trace_id"] = ctx.trace_id
# wrap each actual DSL node runnable: start_node -> execute/validate -> finish_node in finally
# API execute: build RunContext(run_id=uuid.uuid4().hex, workflow_id=workflow_id,
#                              created_by=user.username or str(user.id), input_data=deepcopy(input_data))
# pass it through the host bridge to registry.execute_workflow(..., run_ctx=ctx)
# remove the `_persist_workflow_run` helper and its post-run call in this same commit
```

Run `uv run pytest -m unit tests/unit/workflow/test_registry_recorder.py tests/unit/workflow/test_registry_concurrency.py tests/unit/workflow/test_registry_nesting.py tests/unit/workflow/test_api.py -q` for RED/GREEN, then the task-wide gates. The code sketch uses `deepcopy`/`uuid` at top level per `AGENTS.md`; snapshot YAML must be generated from the exact resolved definition object, not a second DB fetch.

### Task 4: One audited run per chat turn (TC-P3-03)

**Files:** Modify `app/services/agents/chatflow_graph.py`, `app/services/agents/workflow_bridge.py`, and only necessary context plumbing in `app/services/agents/runtime.py`; test `tests/unit/agents/test_workflow_bridge.py`, `tests/unit/agents/test_workflow_runtime.py`, `tests/integration/workflow/test_p3_chat_audit.py`. The focused task does not run or modify the existing live-service agent integration suites.

**Interfaces:** Keep existing public `build_chatflow_graph(workflow_id, checkpointer)` and `WorkflowAppRuntime` interfaces. The host bridge gains a private keyword-only context pathway so `registry.execute_workflow(..., run_ctx=RunContext(...))` receives `trigger="chat"`, `kind` from selected definition, `mode="release"`, session ID, current user identity and isolated `{"messages": ...}` payload. Existing `execute_host_workflow(workflow_id, payload)` calls retain default behavior.

- [x] RED tests call two turns in the same session, asserting two distinct root `run_id`s, the same session ID, `trigger=chat`, exact turn inputs, and no stale context after a failed turn. Stream and nonstream paths must both reach this path; the wrapper's checkpointer `thread_id` is the session source and config metadata supplies the authenticated user. A nested chatflow child inherits session/owner and root trace.
- [x] Implement context extraction at the wrapper/bridge seam; keep one new context per invocation and no module-global current-session variable. Pass the context into `_execute_current_workflow` without widening the engine's public signature. Avoid sharing the runtime/request DB `Session` with the workflow worker; the bridge only reads definitions with its own session and the recorder opens separate ones.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit each chatflow turn`; independent review confirms ownership propagation and both invoke modes.

Pin the chat seam with a test like this before changing the bridge:

```python
config = {"configurable": {"thread_id": "session-a"}, "metadata": {"user_id": 17, "username": "ada"}}
await graph.ainvoke({"messages": [HumanMessage(content="hello")]}, config=config)
await graph.ainvoke({"messages": [HumanMessage(content="next")]}, config=config)
assert [ctx.session_id for ctx in recorder.started_runs] == ["session-a", "session-a"]
assert len({ctx.run_id for ctx in recorder.started_runs}) == 2
assert all(ctx.trigger == "chat" and ctx.mode == "release" for ctx in recorder.started_runs)

# chatflow wrapper's async node receives RunnableConfig and reads thread_id/user metadata;
# execute_host_workflow(..., run_ctx=RunContext(run_id=uuid.uuid4().hex,
#     workflow_id=workflow_id, session_id=session_id, trigger="chat",
#     created_by=username)) runs in the worker. Registry replaces input_data
# with the normalized initial["input"] for this turn.
```

The second test invokes the existing `_stream` path with the same config and checks one additional run. Run `uv run pytest -m unit tests/unit/agents/test_workflow_bridge.py tests/unit/agents/test_workflow_runtime.py -q`, then the verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_chat_audit.py -q`, then task-wide gates.

### Task 5: Genuine Langfuse callback, span and usage correlation (TC-P3-05)

**Gate:** EXP-CALLBACK is CLOSED in `docs/changelog/workflow-reimp/p3-callback-exploration.md`, with three reproduced exit-0 scripts under `docs/changelog/workflow-reimp/evidence/p3-callback/`. It demonstrated SDK root `trace_context`, callback propagation, usage, threadpool/Send/child context isolation, and a concurrency-safe span handoff. Task 5 implements and tests that recipe in production code; the experiment is not a substitute for production TDD. Ordinary LangChain `metadata.trace_id` alone is not the SDK root trace ID; do not use shared `last_trace_id`.

**Files:** Modify `app/workflow/nodes/llm_node.py`, host `app/main.py`/`app/core/observability.py` only as experiment requires, and the private node-audit metadata path from Task 3. Test `tests/unit/workflow/nodes/test_llm_node_callbacks.py`, `tests/integration/workflow/test_p3_langfuse_offline.py` (offline exporter, fake LLM, no network).

**Interfaces:** Consume `NodeDeps.callbacks: list[Any] | None` and `RunContext.trace_id`; produce LLM `NodeMeta.span_id` and `NodeMeta.tokens={"in": int,"out": int,"total": int}` from actual response/SDK evidence, plus exported Langfuse spans carrying the persisted trace ID. The engine does not import `langfuse` or host packages; SDK setup stays in the host composition root.

- [x] RED unit test proves each tenacity attempt preserves the parent LangChain callback manager/config and adds any distinct `NodeDeps.callbacks` by identity, including retries; `callbacks=None` is compatible. Test the actual response's `usage_metadata` mapping to `NodeMeta.tokens` and that persisted prompt/input content follows the existing audit redaction and truncation rules rather than bypassing them. Verify no shared mutable callback state leaks between concurrent runs.
- [x] RED offline SDK test using the genuine Langfuse callback and in-memory/offline exporter verified by EXP-CALLBACK: execute fake LLM, inspect exporter span context/attributes for the trace ID, LLM child span ID and token counts, and assert the same identifiers in `workflow_runs`/`workflow_node_runs`. Include exporter failure/delay and disabled tracing; business run remains successful. Do not replace this test with a mock CallbackHandler or claim remote UI visibility.
- [x] Implement the EXP-proven SDK root `trace_context` recipe at the host boundary and the callback's `on_chat_model_start` handoff after its superclass call. The exploratory handler accesses `self.runs[run_id].id`/`.trace_id` and sends them to a per-invocation mutable Probe in a `ContextVar`; a private `base.py` current-`NodeMeta` helper can receive the Probe without importing host packages. `on_llm_end` takes usage for the same callback run ID. The production adapter must feature-detect/protect against SDK `runs` internal changes and degrade to missing span metadata, not failed business execution. Preserve parent callback manager/config and add distinct `NodeDeps.callbacks` only; do not replace or duplicate upstream callbacks. Reset contexts on retries, exceptions and Send sibling completion. Avoid random `span_id`, stale globals and shared `last_trace_id`. Keep tenacity as retry owner.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): correlate llm spans with run audit`; independent review inspects exporter evidence and exact ID equality.

The callback call contract can be tested without guessing SDK internals:

```python
fake_client = RecordingChatModel(AIMessage(content="ok", usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5}))
parent_callback = RecordingCallback()
callback = RecordingCallback()
node = LLMNode(key="llm", config=llm_config, inputs={"user_prompt": "hi"}, deps=NodeDeps(chat_model_factory=lambda _ref, _opts: fake_client, callbacks=[callback]))
RunnableLambda(lambda _: node.execute(pool)).invoke({}, config={"callbacks": [parent_callback]})
recorded_callbacks = callback_instances(fake_client.calls[0]["config"]["callbacks"])
assert parent_callback in recorded_callbacks
assert recorded_callbacks.count(callback) == 1
assert fake_client.calls[0]["messages"][0].content is not None

# For each tenacity attempt, merge the current parent RunnableConfig/manager
# with distinct deps.callbacks, retaining parent metadata and configurable.
# Pass the merged config to invoke; install/reset an invocation-local Probe
# around that call. Use the proven SDK recipe in the exploration record.
```

`RecordingChatModel` is a tiny local test double with `calls: list[dict]` and `invoke(self, messages, config=None)` that appends those arguments and returns the supplied `AIMessage`; `callback_instances` normalizes a list or parent callback manager to its handler list in the test. Neither makes a network call. After the written EXP-CALLBACK gate, add the SDK-specific exporter test using only its proven API. Run `uv run pytest -m unit tests/unit/workflow/nodes/test_llm_node_callbacks.py -q`, then `uv run pytest -m integration tests/integration/workflow/test_p3_langfuse_offline.py -q` with disabled network, then task-wide gates.

### Task 6: Runs API, consistent owner filtering and old-list deprecation (TC-P3-06)

**Files:** Modify `app/workflow/api.py`, `app/core/config.py`; add `tests/unit/workflow/test_api_runs_p3.py`, `tests/integration/workflow/test_p3_runs_api.py`. Keep existing `tests/unit/workflow/test_api.py` compatibility coverage.

**Interfaces:** Existing `GET /workflows/{workflow_id}/runs` remains paginated when `root_run_id` omitted. With `root_run_id`, return a parent/descendant tree including `parent_node_key`. New `GET /runs?session_id=` returns cross-workflow session runs. Existing `GET /workflows/{workflow_id}/runs/{run_id}` detail adds `nodes` with `sub_run_id` and node metadata. Responses retain current unified envelope and relevant rate-limit key. Add a single host-private query filter taking `(db, user)` and returning authorized run IDs/rows; reuse it for list/tree/detail/session.

- [x] RED auth tests seed admin, owner A, owner B, and orphan/non-session runs. Admin sees all; A sees only A session roots and descendants through all four query forms; guessed B root/child IDs and workflow ID fail with nonrevealing 404 or empty list as appropriate. Session ownership comes from `app.models.session.Session.user_id`, not an untrusted `created_by` string. Preserve current non-session visibility. Test mixed-workflow descendants, pagination counts after auth filter, missing parent, and deleted session row according to the same anti-enumeration predicate.
- [x] RED shape tests: root query returns complete ordered tree with child `parent_node_key`; node detail includes attempt/iteration/status/inputs/outputs/error/span/tokens/meta/sub_run_id; old flat list still works and has all additive summary fields. Assert the old flat list always sends a deprecation hint (for example `Deprecation: true`); with a test-configured `WORKFLOW_RUNS_SUNSET_AT` HTTP-date it additionally sends `Sunset`, while an unset value omits `Sunset`. Reject malformed configured dates, document date format and one-version-cycle policy. No production date is required before implementation.
- [x] Regression API execute test ensures one persisted root row from Task 3's atomic recorder switch, including `created_by` and actual inputs; retain response metadata and legacy `execution_logs` serialization.
- [x] Implement one authorization predicate applied before count, pagination and serialization; build tree from authorized rows only and sort deterministically by start/id. Thread blocking query work in async routes. Confirm `_persist_workflow_run` was already removed in Task 3. Register `/runs` before dynamic `/workflows/{workflow_id}` paths if routing order requires it. Add rate limiting and auth dependency to every new route.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): expose authorized run trees`; independent review tries all ID-guessing paths and checks old endpoint contract.

Use a single DB-level authorization expression before pagination or projection, with child rows carrying the parent session ID:

```python
def _visible_runs_stmt(user: User):
    stmt = select(WorkflowRun)
    if user.username in settings.WORKFLOW_ADMIN_USERNAMES:
        return stmt
    own_session_ids = select(SessionRow.id).where(SessionRow.user_id == user.id)
    return stmt.where(or_(WorkflowRun.session_id.is_(None), WorkflowRun.session_id.in_(own_session_ids)))

# old route, after envelope creation:
headers = {"Deprecation": "true"}
if settings.WORKFLOW_RUNS_SUNSET_AT is not None:
    headers["Sunset"] = format_datetime(settings.WORKFLOW_RUNS_SUNSET_AT, usegmt=True)
```

Import `SessionRow` as the host model, `or_` from SQLAlchemy, and `format_datetime` from `email.utils` at file top. The sample predicate must be applied to the existing `workflow_id` filter, count, root-tree fetch, detail and global session fetch; enforce 404 for unauthorized detail/root. With `Sunset` unset, omit that header. Run `uv run pytest -m unit tests/unit/workflow/test_api_runs_p3.py tests/unit/workflow/test_api.py -q`, then verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_runs_api.py -q`, then task-wide gates.

### Task 7: Serial/parallel loop and fan-out node audit (TC-P3-08)

**Files:** Modify `app/workflow/nodes/loop_node.py`, `app/workflow/graph_builder.py`, `app/workflow/registry.py`, `app/workflow/nodes/base.py` (private invocation context only), and `app/services/workflow/db_run_recorder.py` (private pending-row map only). Test `tests/unit/workflow/test_p3_loop_audit.py`, `tests/integration/workflow/test_loop_audit.py`, extending existing `tests/unit/workflow/test_loop_parallel.py`, `test_fanout.py` where it prevents duplicated fixtures.

**Interfaces:** Consume `NodeMeta.iteration_index` and `NodeMeta.meta`; produce one `workflow_node_runs` row for every executed DSL body member instance, with 0-based loop index. A logical loop activation has one `loop` node row: the synthetic cursor may execute multiple times, but first tick starts that row and terminal/failed tick finishes it. Its warning meta is `{"warnings": ["loop_max_iterations_hit"]}` only when the bound is hit. Subworkflow node's `sub_run_id` remains attached to the correct parent instance. Do not define P8 precise dispatch iteration numbering or run-level warning.

- [x] RED PostgreSQL tests: serial loop with N iterations gives N rows per body node with `0..N-1`, but exactly one `loop` row across N+1 synthetic cursor ticks; parallel `Send` gives exactly one row per actual body instance, including same-key overlapping starts, reverse finish order, distinct inputs/outputs and failed instance; fan-out branches each have rows and join starts after both complete. Ordinary dispatch cycle K turns gives K rows per member ordered by `started_at`/ID, and downstream exit follows the cycle, without asserting precise `iteration_index` or P8 max-cycles warnings.
- [x] RED bound tests: serial while/items and parallel items that hit `max_iterations` write the exact warning to loop node `meta`, while ordinary exit has `{}`; `raise_on_max` records a failed loop node and failed run. Test empty parallel items and a branch that skips a body member: no phantom body row. Include a loop body that invokes a task subworkflow to ensure child run/node audit remains separate from the parent iteration; nested loop-in-loop is prohibited by contract and is not added.
- [x] Implement audit around the real graph invocation points: serial cursor, per-instance parallel body members inside the compiled child, and normal nodes. For each loop activation create an opaque ID in the private cursor state and keep only its opaque activation tag in the engine run-local collector. The host recorder alone owns the pending DB row ID map keyed by `(run_id, loop_key, activation_id)` under a small lock; it reads the private node invocation context, while the engine never sees DB row IDs. First cursor tick calls `start_node`, subsequent ticks do not; terminal tick calls `finish_node` while a private invocation-local handle binding selects that exact row. On body/cursor exception, registry drains pending handles and finishes those loop rows failed before `finish_run`. The handle is removed after finish and cannot leak to a later run. This private mechanism does not change the four public recorder signatures and does not depend on a `ContextVar` stack surviving between graph ticks. Carry body index from `LoopNode._iteration_view`/`ITERATION_KEY` through invocation-local scope; never read a mutable global `sys.iteration_index` from another Send worker. Capture the cursor reason at decision time and transfer only the loop max warning into `NodeMeta.meta`. Keep outputs and legacy logs business-compatible.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit loop and parallel instances`; independent review checks exact row cardinality and explicit P8 exclusion.

Pin row cardinality and warning shape with explicit PostgreSQL assertions:

```python
body_rows = session.exec(select(WorkflowNodeRunAsset).where(
    WorkflowNodeRunAsset.run_id == root_id,
    WorkflowNodeRunAsset.node_key == "body_task",
).order_by(WorkflowNodeRunAsset.iteration_index)).all()
assert [row.iteration_index for row in body_rows] == [0, 1, 2]
assert len({row.id for row in body_rows}) == 3
loop_rows = session.exec(select(WorkflowNodeRunAsset).where(
    WorkflowNodeRunAsset.run_id == root_id,
    WorkflowNodeRunAsset.node_key == "bounded_loop",
)).all()
assert loop_rows[-1].meta == {"warnings": ["loop_max_iterations_hit"]}
assert len(loop_rows) == 1  # synthetic cursor ran four times, one logical loop activation

# Invocation wrapper builds NodeMeta(iteration_index=iteration_index,
#                                   meta={"warnings": ["loop_max_iterations_hit"]} if max_hit else {})
# Parallel index is read from the current Send payload's ITERATION_KEY, not a shared field.
# Private cursor state carries an activation_id across ticks; the run-local
# pending map stores its DB row handle, and the final tick binds that handle
# only around finish_node. A failed run closes pending loop handles as failed.
```

For the task-subworkflow-in-loop case assert every child has `parent_run_id == root_id`, `root_run_id == root_id`, and its own node rows; the parent's subworkflow node rows retain their individual iteration indexes and `sub_run_id`s. Run `uv run pytest -m unit tests/unit/workflow/test_p3_loop_audit.py tests/unit/workflow/test_loop_parallel.py tests/unit/workflow/test_fanout.py -q`, then verified-DB `uv run pytest -m integration tests/integration/workflow/test_loop_audit.py -q`, then task-wide gates.

### Task 8: Debug retention without scheduler (TC-P3-09)

**Files:** Create `app/services/workflow/run_retention.py`; modify `app/core/config.py`; document operations in `docs/changelog/workflow-reimp/README.md` or P3 acceptance companion; test `tests/unit/workflow/test_run_retention.py`, `tests/integration/workflow/test_p3_retention.py`.

**Interfaces:** Host function `delete_expired_debug_runs(session: Session, *, now: datetime, ttl: timedelta) -> int` returns the number of deleted root trees. It deletes only root `mode="debug"` runs older than cutoff and their debug descendants transactionally via explicit selection/FK cascade; `WORKFLOW_DEBUG_RUN_TTL` is a positive integer number of days, default 7, converted to `timedelta(days=...)`. No new scheduler or engine-to-host dependency is added. The actual callable signature is host-private.

- [x] RED tests insert expired completed debug root+child+node rows, an expired `running` debug root, an expired completed debug root with a `running` child, fresh debug root, old release root, old release child, and boundary timestamp; assert only the fully completed expired debug tree is deleted. A release descendant blocks deletion of its whole ancestor tree. Verify a DB error rolls back the transaction; zero matches returns zero.
- [x] Implement one explicit host cleanup function, no auto-started worker. Document guarded manual SQL using `WHERE mode='debug' AND created_at < :cutoff` plus a preview `SELECT count(*)` and the disposable-DB demonstration. Production operator must supply the approved DB URL and cut-off; this plan does not execute cleanup. Note the FK cascade effect on node rows.
- [x] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): support debug audit retention`; independent review verifies default 7 days and unchanged release retention.

The deletion predicate and boundary assertion are concrete:

```python
cutoff = now - timedelta(days=7)
deleted = delete_expired_debug_runs(session, now=now, ttl=timedelta(days=7))
assert deleted == 1
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "expired-debug")).first() is None
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "old-release")).one().status == "success"
assert session.exec(select(WorkflowRun).where(WorkflowRun.run_id == "at-cutoff-debug")).one().mode == "debug"

# First select candidate roots with mode == "debug" and created_at < cutoff.
# Reject a candidate tree containing a running root/descendant or any release
# descendant, then delete its debug rows in one transaction; FK CASCADE removes
# their node rows. Recheck after locking/inside the transaction before deletion.
```

Run `uv run pytest -m unit tests/unit/workflow/test_run_retention.py -q`, then verified-DB `uv run pytest -m integration tests/integration/workflow/test_p3_retention.py -q`, then task-wide gates. The manual SQL documented for operators must use the same strict `< cutoff` boundary and first preview affected root IDs/count.

## Whole-branch acceptance and evidence handoff

The handoff order is mandatory: implementation and independent final code review → persist evidence
before temporary workspace cleanup → invoke `rdp-verification` with the `rdp-imp` acceptance rules →
reconcile original DoD/navigation/reports → branch delivery decision. No push or merge is pre-authorized.

- [x] After Task 8 review, inspect the final diff against TC-P3-01..09 and CONTRACT §§4.11–4.12/4.16–4.17/7. Verify frozen signatures, engine import direction, P8 exclusions, model/migration data preservation, and all route ownership paths. One fresh full-branch reviewer checks the integrated branch once, then fixes are targeted and re-reviewed; avoid repeating broad reviews without new changes.
- [x] Provision a fresh disposable PostgreSQL named `workflow_fix01_test` with a verified isolated URL; capture `SELECT current_database()` and the URL redacted of credentials before migration. Run the additive migration/data preservation test, then **all involved integration tests**, including `tests/integration/workflow`, the focused P3 chat integration in `tests/integration/workflow/test_p3_chat_audit.py`, and offline Langfuse SDK export tests. Never point `make migrate` at ambient development/production. If the environment lacks a disposable DB, report the exact unrun gate instead of claiming acceptance.
- [x] Run `uv run pytest -m unit`, `make lint`, `make typecheck`, plus pytest-cov against changed production modules. Compute ≥80% coverage for newly added/changed P3 code from a saved coverage report; exclude neither difficult branches nor the failure paths above without documented rationale. Capture command, exit code, timestamp, commit SHA, DB identity, and logs.
- [x] Preserve final reports, offline exporter trace/span evidence, migration before/after row evidence, review decisions, and the final coverage XML/HTML summary in a persistent evidence directory **before** any executor temporary directory is cleaned. Redact credentials and message bodies. Store final evidence under `docs/changelog/workflow-reimp/evidence/p3-acceptance/` and record readable command/result and review summaries in `p3-acceptance.md` and `p3-final-review.md` in the same changelog directory.
- [x] Close the RDP acceptance/DoD navigation: update P3 spec checklist and `docs/changelog/workflow-reimp/README.md` links to the accepted evidence, mark live Langfuse platform visibility as a separate environment follow-up, and explicitly record P8 dispatch precision deferral. Do this and obtain the final branch review **before** any branch integration/merge. Retain the approved current-branch sequential subagent method.

## Conditions recorded at plan approval (historical)

1. `EXP-CALLBACK` is CLOSED; production Task 5 TDD, SDK-version fallback, retry/exception reset, and offline exporter acceptance remain implementation work, not exploration uncertainty.
2. The old flat runs list keeps a deprecation hint throughout its one-version-cycle compatibility period. `Sunset` is omitted until deployment config fixes a real date; Task 6 tests both configured and unset states. No date decision blocks implementation.
3. A task-owned disposable PostgreSQL has been provisioned at port 15449 (15439 belongs to another project). Keep exact endpoint/database/user guards; Task 1 updates the old migration fixture to this isolated profile and makes historical migration tests restore the incoming head.
4. The contract/spec reconciliation is complete. This implementation plan was approved on 2026-09-25; use the already chosen current-branch sequential subagent method. Any newly discovered frozen contract conflict still requires an explicit decision.

## Execution closure

All eight tasks and final review/acceptance are complete at source `963faa4`. The initial whole-source review required a snapshot-preservation fix; its additional focused round was explicitly approved by the user. Formal signature verification then found an inherited public parameter-name mismatch, corrected to the frozen v2 contract and independently re-reviewed. Historical failed reports are retained, not overwritten. Current verification and all original TC/DoD mappings are in [P3 acceptance](../../changelog/workflow-reimp/p3-acceptance.md). The actual engine loop collector carries opaque activation tags; persisted row handles remain host-owned, superseding the implementation sketch's informal handle wording above. P8 precision and live Langfuse UI remain separate follow-ups. Current branch retained; no push/merge/deploy.
