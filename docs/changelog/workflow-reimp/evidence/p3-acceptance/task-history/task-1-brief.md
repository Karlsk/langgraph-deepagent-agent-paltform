### Task 1: Detached contract data and additive node meta (TC-P3-01/08 foundation)

**Files:** Modify `app/workflow/ports.py`, `app/models/workflow_run.py`; create `alembic/versions/u7c3a9e4b2d1_workflow_node_run_meta.py` (revision `u7c3a9e4b2d1`, checked unused in the present tree); test `tests/unit/workflow/test_ports_p3.py`, `tests/unit/db/test_workflow_db_migration.py`, `tests/integration/workflow/test_p3_meta_migration.py`.

**Interfaces:** Consumes existing `RunContext`, `NodeMeta`, `WorkflowNodeRunAsset`; produces `RunContext.input_data: dict[str, Any]`, `NodeMeta.meta: dict[str, Any]`, `WorkflowNodeRunAsset.meta: dict[str, Any]`. Keep all other frozen fields/signatures untouched. Revision's `down_revision` is the actual current Alembic head determined at implementation, not a guessed ID.

- [ ] Write RED dataclass tests: two instances get distinct mutable dicts; mutating `NodeMeta.meta` or `RunContext.input_data` in one does not change the other. Assert the protocol signatures via typecheck rather than copying a second protocol.
- [ ] Write RED migration integration: in disposable PostgreSQL at prior revision, insert a `workflow_runs` parent and `workflow_node_runs` child with recognizable inputs/outputs/status; upgrade one revision; assert the same IDs/data survive and `meta == {}`; downgrade/upgrade on disposable DB and assert no table drop. Keep migration test isolated from `pg_engine` cleanup logic.
- [ ] Verify each focused test fails for the missing field/column. Add `from dataclasses import field` and both `field(default_factory=dict)` fields; add model JSON column with nonnullable default `{}`; create `op.add_column("workflow_node_runs", sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"))` and downgrade `op.drop_column` only for this new column. Use the database’s existing JSON convention; no extra index or data rewrite.
- [ ] Rerun focused tests and inspect `alembic upgrade` SQL/actual data on disposable DB. Run `uv run pytest -m unit`, `make lint`, `make typecheck`. Commit `feat(workflow): add node audit metadata column` and obtain independent task review.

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
