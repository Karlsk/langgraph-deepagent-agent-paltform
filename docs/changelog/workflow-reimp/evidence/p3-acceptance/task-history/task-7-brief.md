### Task 7: Serial/parallel loop and fan-out node audit (TC-P3-08)

**Files:** Modify `app/workflow/nodes/loop_node.py`, `app/workflow/graph_builder.py`, `app/workflow/registry.py`, `app/workflow/nodes/base.py` (private invocation context only), and `app/services/workflow/db_run_recorder.py` (private pending-row map only). Test `tests/unit/workflow/test_p3_loop_audit.py`, `tests/integration/workflow/test_loop_audit.py`, extending existing `tests/unit/workflow/test_loop_parallel.py`, `test_fanout.py` where it prevents duplicated fixtures.

**Interfaces:** Consume `NodeMeta.iteration_index` and `NodeMeta.meta`; produce one `workflow_node_runs` row for every executed DSL body member instance, with 0-based loop index. A logical loop activation has one `loop` node row: the synthetic cursor may execute multiple times, but first tick starts that row and terminal/failed tick finishes it. Its warning meta is `{"warnings": ["loop_max_iterations_hit"]}` only when the bound is hit. Subworkflow node's `sub_run_id` remains attached to the correct parent instance. Do not define P8 precise dispatch iteration numbering or run-level warning.

- [ ] RED PostgreSQL tests: serial loop with N iterations gives N rows per body node with `0..N-1`, but exactly one `loop` row across N+1 synthetic cursor ticks; parallel `Send` gives exactly one row per actual body instance, including same-key overlapping starts, reverse finish order, distinct inputs/outputs and failed instance; fan-out branches each have rows and join starts after both complete. Ordinary dispatch cycle K turns gives K rows per member ordered by `started_at`/ID, and downstream exit follows the cycle, without asserting precise `iteration_index` or P8 max-cycles warnings.
- [ ] RED bound tests: serial while/items and parallel items that hit `max_iterations` write the exact warning to loop node `meta`, while ordinary exit has `{}`; `raise_on_max` records a failed loop node and failed run. Test empty parallel items and a branch that skips a body member: no phantom body row. Include a loop body that invokes a task subworkflow to ensure child run/node audit remains separate from the parent iteration; nested loop-in-loop is prohibited by contract and is not added.
- [ ] Implement audit around the real graph invocation points: serial cursor, per-instance parallel body members inside the compiled child, and normal nodes. For each loop activation create an opaque ID in the private cursor state and keep only its opaque activation tag in the engine run-local collector. The host recorder alone owns the pending DB row ID map keyed by `(run_id, loop_key, activation_id)` under a small lock; it reads the private node invocation context, while the engine never sees DB row IDs. First cursor tick calls `start_node`, subsequent ticks do not; terminal tick calls `finish_node` while a private invocation-local handle binding selects that exact row. On body/cursor exception, registry drains pending handles and finishes those loop rows failed before `finish_run`. The handle is removed after finish and cannot leak to a later run. This private mechanism does not change the four public recorder signatures and does not depend on a `ContextVar` stack surviving between graph ticks. Carry body index from `LoopNode._iteration_view`/`ITERATION_KEY` through invocation-local scope; never read a mutable global `sys.iteration_index` from another Send worker. Capture the cursor reason at decision time and transfer only the loop max warning into `NodeMeta.meta`. Keep outputs and legacy logs business-compatible.
- [ ] GREEN focused tests, `uv run pytest -m unit`, `make lint`, `make typecheck`; commit `feat(workflow): audit loop and parallel instances`; independent review checks exact row cardinality and explicit P8 exclusion.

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
