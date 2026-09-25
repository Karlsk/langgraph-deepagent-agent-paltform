### Task 2: Host DB RunRecorder with running rows and safe pairing (TC-P3-01)

**Files:** Create `app/services/workflow/db_run_recorder.py` and package file if needed; test `tests/unit/workflow/test_db_run_recorder.py`, `tests/integration/workflow/test_run_recorder.py`. Reuse `app/workflow/logging_conf.py:redact` for secret filtering.

**Interfaces:** Consumes frozen `RunRecorder`, `RunContext`, `NodeMeta`, `RunResult`, `WorkflowRun`, `WorkflowNodeRunAsset`, and a host SQLModel session factory callable. Produces `DbRunRecorder` implementing exactly four frozen methods. Constructor/session factory is host-private; no new engine port. Each method creates, commits/rolls back, and closes its own `Session`.

- [ ] RED integration: `start_run(ctx)` inserts one `running` row containing all ctx fields and sanitized `ctx.input_data`; `finish_run` updates that exact row to success/failed with output, error, duration, node_count and serialized legacy execution logs. Insert a child with different input and assert no parent input leakage. Verify node `running` → success/failed and `meta`, attempt, iteration, sub_run, span and tokens persisted. Test 500-character per-key input and 10,000-character output caps plus Authorization/password redaction, including nested values and malformed/non-JSON-serializable data. Put distinct canary secrets in inputs, outputs, error text, node meta, definition YAML and execution logs; assert none appears in any persisted column or structured log while nonsecret YAML fields remain complete.
- [ ] RED concurrency unit/integration: start the same key twice in isolated execution contexts and finish in reverse order; assert two distinct row IDs and exact outputs/status/iteration pairings. Verify simultaneous recorder operations never share a `Session` object. For a simulated commit failure after start, assert a `running` row remains and the method raises to its best-effort caller (Task 3); do not silently substitute a fabricated success row.
- [ ] Implement the host adapter. A private immutable `ContextVar` tuple stack can hold `(run_id,node_key,row_id)` for each invocation; set/reset around invocation at Task 3's node boundary, and carry row identity across the sync start/finish calls. If the current LangGraph worker propagation makes this impossible, stop this task and use a proven per-invocation alternative without changing frozen port signatures. Do not use an in-memory global dict keyed only by `(run_id,node_key)`. Use independent DB transactions and `logger.exception("workflow_audit_write_failed", ...)` at engine caller boundary.
- [ ] GREEN focused tests, then `uv run pytest -m unit`, `make lint`, `make typecheck`. Commit `feat(workflow): persist run and node audit rows`; independent review checks matching under Send and data preservation.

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
