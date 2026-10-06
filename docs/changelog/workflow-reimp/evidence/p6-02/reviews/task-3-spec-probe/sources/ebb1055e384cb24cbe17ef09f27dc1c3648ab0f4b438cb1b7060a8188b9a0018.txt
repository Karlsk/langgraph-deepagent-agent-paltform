"""Request-local audit pairing, bounded admission and truthful state."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any

import pytest

from app.schemas.workflow_debug import DebugLimits
from app.services.workflow.memory_run_recorder import MemoryRunRecorder
from app.workflow._audit import _LOOP_ACTIVATION, _NODE_META
from app.workflow.models import RunResult
from app.workflow.ports import NodeMeta, RunContext
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_p3_loop_audit import loop_definition
from tests.unit.workflow.test_registry_nesting import _inner_def, _outer_def

pytestmark = pytest.mark.unit


def _limits(*, nodes: int = 1000, size: int = 2_097_152) -> DebugLimits:
    return DebugLimits(
        timeout_seconds=600, request_bytes=2_097_152, process_nodes=nodes, process_bytes=size, result_bytes=2_097_152
    )


def _result(run_id: str, *, failed: bool = False) -> RunResult:
    now = datetime.now(UTC)
    return RunResult(
        workflow_id="wf",
        run_id=run_id,
        output={"partial": "not success"},
        execution_logs=[],
        started_at=now,
        finished_at=now + timedelta(milliseconds=5),
        status="failed" if failed else "success",
        error_message="password=hidden" if failed else None,
    )


def _start(
    recorder: MemoryRunRecorder,
    execution: str,
    *,
    run: str = "r",
    inputs: dict | None = None,
    index: int | None = None,
) -> NodeMeta:
    meta = NodeMeta(execution_id=execution, iteration_index=index)
    token = _NODE_META.set(meta)
    try:
        recorder.start_node(run, "same", "python", inputs if inputs is not None else {})
    finally:
        _NODE_META.reset(token)
    return meta


def _payload_bytes(recorder: MemoryRunRecorder) -> int:
    snapshot = recorder.snapshot()
    return sum(
        len(json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode())
        for items in (
            [r.model_dump() for r in snapshot.runs],
            [n.model_dump() for n in snapshot.nodes],
            [i.model_dump() for i in snapshot.projection_issues],
        )
    )


def test_parallel_same_key_and_reverse_finishes_keep_actual_ids() -> None:
    """Parallel same key and reverse finishes keep actual ids."""
    recorder = MemoryRunRecorder(limits=_limits())
    gate = Barrier(2)

    def worker(i: int) -> None:
        meta = _start(recorder, f"e{i}", inputs={"i": i}, index=i)
        gate.wait(timeout=5)
        recorder.finish_node("r", "same", {"i": i}, "failed" if i else None, meta)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(worker, range(2)))
    records = {node.execution_id: node for node in recorder.snapshot().nodes}
    assert {
        (key, row.inputs["i"], row.outputs["i"], row.status, row.iteration_index) for key, row in records.items()
    } == {("e0", 0, 0, "success", 0), ("e1", 1, 1, "failed", 1)}


def test_repeated_keys_runs_loop_activations_and_child_parent_chain() -> None:
    """Repeated keys runs loop activations and child parent chain."""
    recorder = MemoryRunRecorder(limits=_limits())
    for run, parent in (("r", None), ("child", "r")):
        recorder.start_run(
            RunContext(
                run_id=run,
                workflow_id="wf",
                root_run_id="r",
                parent_run_id=parent,
                parent_node_key="same" if parent else None,
                mode="single_node",
            )
        )
        for i in range(2):
            meta = _start(recorder, f"e{i}", run=run, index=i)
            meta.sub_run_id = "child" if run == "r" else None
            recorder.finish_node(run, "same", {"v": i}, None, meta)
        token = _LOOP_ACTIVATION.set("loop-activation")
        try:
            recorder.start_node(run, "loop", "loop", {})
            recorder.finish_node(run, "loop", {"collected": []}, None, NodeMeta(execution_id="loop-activation"))
        finally:
            _LOOP_ACTIVATION.reset(token)
        recorder.finish_run(run, _result(run, failed=parent is None))
    snapshot = recorder.snapshot()
    assert len(snapshot.nodes) == 6
    assert len({(node.run_id, node.execution_id) for node in snapshot.nodes}) == 6
    assert snapshot.runs[0].status == "failed"
    assert snapshot.runs[0].error == "password=***"
    assert snapshot.runs[1].parent_run_id == "r" and snapshot.runs[1].parent_node_key == "same"
    assert not snapshot.process_incomplete


def test_1000_activations_admitted_1001_stops_admission_and_no_skipped_set_growth() -> None:
    """1000 activations admitted 1001 stops admission and no skipped set growth."""
    recorder = MemoryRunRecorder(limits=_limits())
    for i in range(1000):
        meta = _start(recorder, f"e{i}")
        recorder.finish_node("r", "same", {}, None, meta)
    assert len(recorder.snapshot().nodes) == 1000
    assert not recorder.snapshot().process_incomplete
    for i in range(1000, 5000):
        meta = _start(recorder, f"e{i}")
        recorder.finish_node("r", "same", {}, None, meta)
    snapshot = recorder.snapshot()
    assert len(snapshot.nodes) == 1000
    assert snapshot.process_reasons == ["record_limit"]
    # No history of rejected identities may accumulate in any recorder collection.
    assert all(len(value) <= 1000 for value in vars(recorder).values() if isinstance(value, (dict, set, list)))


def test_start_and_finish_payloads_errors_tokens_and_meta_share_budget() -> None:
    """Start and finish payloads errors tokens and meta share budget."""
    recorder = MemoryRunRecorder(limits=_limits(size=1000))
    meta = _start(recorder, "e", inputs={"text": "界" * 1000})
    meta.meta = {"many": ["x"] * 10000}
    meta.tokens = {str(i): i for i in range(10000)}
    recorder.finish_node("r", "same", {"large": ["界"] * 1000}, "x" * 10000, meta)
    snapshot = recorder.snapshot()
    assert snapshot.nodes[0].status == "failed"
    assert snapshot.nodes[0].outputs is None
    assert snapshot.nodes[0].meta is None and snapshot.nodes[0].tokens is None
    assert snapshot.process_incomplete and "byte_limit" in snapshot.process_reasons
    assert _payload_bytes(recorder) <= 1000


def test_formal_limits_and_snapshot_isolation() -> None:
    """Formal limits and snapshot isolation."""
    recorder = MemoryRunRecorder(limits=_limits())
    original = {"text": "x" * 501, "password": "hidden"}
    meta = _start(recorder, "e", inputs=original)
    meta.meta = {"text": "x" * 501, "auth": "Authorization: Bearer hidden"}
    meta.tokens = {"in": 2, "out": 3, "total": 5}
    recorder.finish_node("r", "same", {"text": "x" * 10001}, "x" * 10001, meta)
    row = recorder.snapshot().nodes[0]
    assert row.inputs == {"text": "x" * 500 + "...(truncated)", "password": "***REDACTED***"}
    assert row.outputs == {"text": "x" * 10000 + "...(truncated)"}
    assert row.error == "x" * 10000 + "...(truncated)"
    assert row.meta == {"text": "x" * 500 + "...(truncated)", "auth": "Authorization: ***"}
    assert row.tokens == {"in": 2, "out": 3, "total": 5}
    row.inputs["text"] = "changed"
    meta.meta["text"] = "changed"
    assert recorder.snapshot().nodes[0].inputs["text"] != "changed"
    assert original["password"] == "hidden"  # noqa: S105 — explicit fake redaction canary


def test_missing_finish_stays_running_and_does_not_fabricate_nodes() -> None:
    """Missing finish stays running and does not fabricate nodes."""
    recorder = MemoryRunRecorder(limits=_limits())
    _start(recorder, "e")
    recorder.finish_node("r", "missing", {}, None, NodeMeta(execution_id="unknown"))
    snapshot = recorder.snapshot()
    assert len(snapshot.nodes) == 1 and snapshot.nodes[0].status == "running"
    assert snapshot.process_incomplete and "recorder_error" in snapshot.process_reasons


def test_collector_projection_failure_marks_incomplete_without_changing_root_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collector projection failure marks incomplete without changing root status."""
    recorder = MemoryRunRecorder(limits=_limits())
    recorder.start_run(RunContext(run_id="r", workflow_id="wf", mode="single_node"))
    meta = _start(recorder, "e")

    def fail(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("password=hidden")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.workflow.memory_run_recorder._project_debug_payload", fail)
        recorder.finish_node("r", "same", {}, None, meta)
    recorder.finish_run("r", _result("r", failed=True))
    snapshot = recorder.snapshot()
    assert snapshot.process_reasons == ["recorder_error"]
    assert snapshot.nodes[0].status == "running"
    assert snapshot.runs[0].status == "failed"
    assert "hidden" not in snapshot.model_dump_json()


@pytest.mark.parametrize("size", [1, 2, 5, 6, 64, 300])
def test_tiny_budgets_omit_records_and_never_fabricate_terminal(size: int) -> None:
    """Tiny budgets omit records and never fabricate terminal."""
    recorder = MemoryRunRecorder(limits=_limits(size=size))
    recorder.start_run(RunContext(run_id="r", workflow_id="wf", mode="single_node"))
    meta = _start(recorder, "e")
    recorder.finish_node("r", "same", {}, None, meta)
    recorder.finish_run("r", _result("r"))
    snapshot = recorder.snapshot()
    assert not snapshot.nodes
    assert snapshot.process_incomplete and snapshot.process_reasons == ["byte_limit"]
    assert _payload_bytes(recorder) <= max(size, 6)  # Three mandatory empty JSON arrays need six framing bytes.


def test_missing_finish_alone_is_explicitly_incomplete() -> None:
    """Missing finish alone is explicitly incomplete."""
    recorder = MemoryRunRecorder(limits=_limits())
    _start(recorder, "e")
    snapshot = recorder.snapshot()
    assert snapshot.nodes[0].status == "running"
    assert snapshot.process_incomplete and "recorder_error" in snapshot.process_reasons


@pytest.mark.parametrize("tokens", [{"api_token": 9}, {"in": "bad"}, {"in": float("nan")}])
def test_invalid_token_projection_omits_tokens_without_losing_actual_finish(tokens: Any) -> None:
    """Invalid token projection omits tokens without losing actual finish."""
    recorder = MemoryRunRecorder(limits=_limits())
    meta = _start(recorder, "e")
    meta.tokens = tokens
    recorder.finish_node("r", "same", {"ok": True}, None, meta)
    snapshot = recorder.snapshot()
    assert snapshot.nodes[0].status == "success"
    assert snapshot.nodes[0].outputs == {"ok": True}
    assert snapshot.nodes[0].tokens is None
    assert snapshot.process_incomplete
    assert any(issue.kind == "non_json_value" for issue in snapshot.projection_issues)


@pytest.mark.parametrize("offset,admitted", [(-1, False), (0, True), (1, True)])
def test_process_run_admission_exact_utf8_boundary(offset: int, admitted: bool) -> None:
    """Process run admission exact utf8 boundary."""
    expected = {
        "run_id": "r",
        "workflow_id": "界",
        "root_run_id": "r",
        "parent_run_id": None,
        "parent_node_key": None,
        "kind": "task",
        "mode": "single_node",
        "base_version": 1,
        "status": "running",
        "duration_ms": None,
        "error": None,
    }
    size = len(json.dumps(expected, ensure_ascii=False, separators=(",", ":")).encode()) + 6
    recorder = MemoryRunRecorder(limits=_limits(size=size + offset))
    recorder.start_run(RunContext(run_id="r", workflow_id="界", mode="single_node"))
    assert bool(recorder.snapshot().runs) is admitted
    assert _payload_bytes(recorder) <= size + offset


def test_finish_does_not_take_another_same_key_activation_or_request() -> None:
    """Finish does not take another same key activation or request."""
    first = MemoryRunRecorder(limits=_limits())
    second = MemoryRunRecorder(limits=_limits())
    m0 = _start(first, "e0", inputs={"i": 0})
    m1 = _start(first, "e1", inputs={"i": 1})
    _start(second, "e0", inputs={"i": 2})
    first.finish_node("r", "same", {"i": 1}, None, m1)
    first.finish_node("r", "same", {"i": 0}, None, m0)
    assert [(n.execution_id, n.outputs) for n in first.snapshot().nodes] == [("e0", {"i": 0}), ("e1", {"i": 1})]
    assert second.snapshot().nodes[0].status == "running"


def test_unsafe_identity_or_missing_start_context_never_creates_guessed_record() -> None:
    """Unsafe identity or missing start context never creates guessed record."""
    recorder = MemoryRunRecorder(limits=_limits())
    recorder.start_node("r", "same", "python", {})
    _start(recorder, "x" * 1_000_000)
    _start(recorder, "password=hidden")
    snapshot = recorder.snapshot()
    assert not snapshot.nodes
    assert snapshot.process_reasons == ["recorder_error"]


def test_duplicate_start_does_not_overwrite_or_restart_timing() -> None:
    """Duplicate start does not overwrite or restart timing."""
    recorder = MemoryRunRecorder(limits=_limits())
    meta = _start(recorder, "e", inputs={"first": True})
    _start(recorder, "e", inputs={"first": False})
    recorder.finish_node("r", "same", {}, None, meta)
    assert recorder.snapshot().nodes[0].inputs == {"first": True}
    assert recorder.snapshot().process_reasons == ["recorder_error"]


@pytest.mark.parametrize("parallel", [False, True])
def test_real_registry_loop_and_send_use_the_same_actual_audit_identity(parallel: bool) -> None:
    """Real registry loop and send use the same actual audit identity."""
    recorder = MemoryRunRecorder(limits=_limits())
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition(parallel=parallel))
    result = registry.execute_workflow(
        "wf_test", {}, run_ctx=RunContext(run_id="r", workflow_id="wf_test", mode="single_node")
    )
    snapshot = recorder.snapshot()
    assert result.status == "success"
    assert not snapshot.process_incomplete
    assert len(snapshot.nodes) == 4
    assert len({node.execution_id for node in snapshot.nodes}) == 4
    assert all(node.status == "success" for node in snapshot.nodes)
    assert sorted(node.iteration_index for node in snapshot.nodes if node.node_key == "body_task") == [0, 1, 2]
    assert snapshot.runs[0].run_id == result.run_id


def test_real_nested_registry_retains_child_parent_and_subrun_link() -> None:
    """Real nested registry retains child parent and subrun link."""
    recorder = MemoryRunRecorder(limits=_limits())
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(_inner_def())
    registry.register_workflow(_outer_def("wf_outer", "wf_inner"))
    result = registry.execute_workflow(
        "wf_outer", {}, run_ctx=RunContext(run_id="r", workflow_id="wf_outer", mode="single_node")
    )
    snapshot = recorder.snapshot()
    assert result.status == "success" and not snapshot.process_incomplete
    child = next(run for run in snapshot.runs if run.run_id != "r")
    parent_node = next(node for node in snapshot.nodes if node.node_key == "sub_1")
    assert child.parent_run_id == child.root_run_id == "r"
    assert child.parent_node_key == parent_node.node_key
    assert parent_node.sub_run_id == child.run_id
    assert all(run.mode == "single_node" for run in snapshot.runs)
