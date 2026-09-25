### Task 3: Registry lifecycle, identity, nested runs and API duplicate-write preparation (TC-P3-02/04/07)

**Files:** Modify `app/workflow/registry.py`, `app/workflow/nodes/base.py`, `app/workflow/graph_builder.py`, `app/workflow/nodes/subworkflow_node.py`, `app/services/agents/workflow_bridge.py`, `app/workflow/api.py`, `app/main.py` as required by actual wiring. Test `tests/unit/workflow/test_registry_recorder.py`, `tests/unit/workflow/test_registry_concurrency.py`, `tests/unit/workflow/test_registry_nesting.py`, `tests/unit/workflow/test_graph_builder.py`, `tests/unit/workflow/test_api.py`.

**Interfaces:** Consumes Task 2 `DbRunRecorder` and frozen `RunRecorder`/`RunContext`/`NodeMeta`. Produces `WorkflowRegistry.execute_workflow(workflow_id, payload, *, version=None, run_ctx=None) -> RunResult` unchanged and `_run_nested` three-key envelope unchanged. A private node invocation helper scopes row pairing and safely calls `start_node` before execution and `finish_node` in `finally`; no new public graph contract.

- [ ] RED fake-recorder tests: root starts once/finishes once; every executed DSL node has one paired start/finish, failure retains already-run node events; fake recorder raising at any of four calls does not alter business output/status. Include `build_initial_state` validation failure: no bogus successful run, and document whether a run start was reached under §4.11 order. Assert actual **normalized** inputs, including DSL defaults, are detached in `RunContext.input_data`, `sys.run_id == RunResult.run_id == RunContext.run_id`, and `sys.trace_id == RunContext.trace_id`; `VarPool` can resolve `sys.trace_id`. RED API test: one execute call produces only the recorder row even when old persistence helper is patched to raise.
- [ ] RED nested tests: child `run_id` differs, `root_run_id` and `trace_id` match root, `parent_run_id`/`parent_node_key` correct, child `input_data` equals its actual payload, and child node rows use child run ID. Parent subworkflow node `NodeMeta.sub_run_id` points to child, including when the child raises or returns failure; capture lineage before invoking the child so its failure cannot erase the link. Preserve the already removed `_merge_inner_logs` prefix behavior and assert legacy `execution_logs` remains available without prefixed node names. Assert selected definition's full YAML and version stay pinned through a concurrent save/rebuild; use the existing definition snapshot renderer or equivalent engine-local YAML serialization without importing host store from engine.
- [ ] RED concurrency: two runs of the same workflow overlap without a per-workflow execution lock; registration/update remains atomic under `_meta_lock`; callback/collector/context tokens reset after success and failure. `recorder=None` CLI execution still works.
- [ ] Implement registry context before state creation, then overwrite state `sys` IDs with context IDs while preserving `started_at`; keep frozen six-step order. Use a private helper for best-effort recorder calls that logs `logger.exception` without leaking inputs. Wrap DSL runnable including output-contract failure so `finish_node` sees the error. Invoke recorder around synthetic loop cursor and actual body invocations in Task 7; do not count compile-only completion barriers as DSL nodes. Ensure host composition root injects the adapter once and does not pass the request session to the process registry. **In the same Task 3 commit**, update the API execute route to pass a `RunContext(created_by=...)` and remove `_persist_workflow_run` and its call. This is an atomic writer switch; no intermediate commit has both DB writers active.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit registry and nested execution`; independent reviewer checks frozen signatures, snapshot pinning, no run lock, and no `app.core` import in engine.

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
