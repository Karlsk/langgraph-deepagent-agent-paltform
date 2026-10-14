"""Lifecycle regressions through real compiled graphs and a recording port."""

import logging
from functools import partial
from copy import deepcopy
from typing import Any

import pytest
import structlog
import yaml

from app.core.logging import get_structlog_processors
from app.workflow import _audit, dsl
from app.workflow._audit import _NODE_META
from app.workflow.nodes.base import get_run_collector
from app.workflow.var_pool import VarPool
from app.workflow.ports import NodeMeta, RunContext
from app.workflow.registry import _RUN_CONTEXT, _RUN_STACK, RunResult, WorkflowRegistry
from tests.unit.workflow.test_graph_builder import ProbeNode, make_definition, make_node
from tests.unit.workflow.test_registry_nesting import _outer_def

pytestmark = pytest.mark.unit


class Recorder:
    """Capture the frozen port calls without external IO."""

    def __init__(self, fail: str = "") -> None:
        """Choose one failing port method, if any."""
        self.fail = fail
        self.started: list[RunContext] = []
        self.finished: list[RunResult] = []
        self.nodes: list[tuple[str, str, str, dict]] = []
        self.ends: list[tuple[str, str, dict | None, str | None, NodeMeta]] = []

    def _check(self, method: str) -> None:
        if self.fail == method:
            raise RuntimeError("SQL parameters ('payload-canary-947',)")

    def start_run(self, ctx: RunContext) -> None:
        self.started.append(ctx)
        self._check("start_run")

    def finish_run(self, run_id: str, result: RunResult) -> None:
        self.finished.append(result)
        self._check("finish_run")

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        self.nodes.append((run_id, node_key, node_type, deepcopy(inputs)))
        self._check("start_node")

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta) -> None:
        self.ends.append((run_id, node_key, deepcopy(outputs), error, deepcopy(meta)))
        self._check("finish_node")


def _identity_definition() -> dsl.WorkflowDefinition:
    """Read normalized defaults and run identity via the actual node resolver."""
    values = {name: {"ref": ["sys", name]} for name in ("run_id", "trace_id")}
    values["locale"] = {"ref": ["input", "locale"]}
    return make_definition(
        inputs=[
            dsl.FieldDef(key="name", type=dsl.FieldType.str),
            dsl.FieldDef(key="locale", type=dsl.FieldType.str, required=False, default="en"),
        ],
        nodes=[make_node("a", inputs=values)],
        outputs=[dsl.FieldDef(key=name, type=dsl.FieldType.str) for name in values],
        result_bindings={"a": {name: {"ref": ["nodes", "a", "outputs", name]} for name in values}},
    )


def test_normalized_detached_inputs_identity_and_paired_nodes() -> None:
    """Record actual defaults, sys identity and value inputs once."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(_identity_definition())
    payload = {"name": "Ada"}
    result = registry.execute_workflow("wf_test", payload)
    assert result.status == "success"
    assert len(recorder.started) == len(recorder.finished) == 1
    ctx = recorder.started[0]
    assert ctx.input_data == {"name": "Ada", "locale": "en"}
    assert ctx.input_data is not payload
    payload["name"] = "changed"
    assert ctx.input_data["name"] == "Ada"
    assert result.run_id == result.output["run_id"] == ctx.run_id == ctx.root_run_id
    assert len(ctx.trace_id) == 32 and ctx.trace_id == result.output["trace_id"]
    assert recorder.nodes == [
        (ctx.run_id, "a", "probe", result.output),
        (ctx.run_id, "formal_result_0", "output", result.output),
    ]
    assert recorder.ends[0][:4] == (ctx.run_id, "a", result.output, None)
    assert yaml.safe_load(ctx.definition_snapshot)["workflow_id"] == "wf_test"
    assert _RUN_CONTEXT.get() is None and _RUN_STACK.get() == () and get_run_collector() is None


@pytest.mark.parametrize("method", ["start_run", "finish_run", "start_node", "finish_node"])
def test_recorder_exceptions_are_safe_and_do_not_change_result(method: str) -> None:
    """Each audit boundary is best effort without exposing exception payloads."""
    recorder = Recorder(method)
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    with structlog.testing.capture_logs() as logs:
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "success" and result.output == {"value": "from_a"}
    assert len(recorder.finished) == 1
    assert len(recorder.nodes) == len(recorder.ends) == 2
    assert any(log["event"] == "workflow_recorder_failed" for log in logs)
    assert "payload-canary-947" not in repr(logs)
    assert _RUN_CONTEXT.get() is None and get_run_collector() is None


def test_partial_recorder_method_failure_remains_best_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    """An audit callback without __name__ cannot alter the successful workflow result."""
    recorder = Recorder("start_run")
    monkeypatch.setattr(recorder, "start_run", partial(recorder.start_run))
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    with structlog.testing.capture_logs() as logs:
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "success" and result.output == {"value": "from_a"}
    assert len(recorder.finished) == 1
    assert any(log["event"] == "workflow_recorder_failed" for log in logs)
    assert "payload-canary-947" not in repr(logs)


def test_output_contract_failure_closes_node_and_keeps_prior_logs() -> None:
    """The wrapper finishes failed validation after preserving prior execution."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            nodes=[make_node("a"), make_node("b", inputs={"value": 2})],
            edges=[dsl.Edge(source="a", target="b"), dsl.Edge(source="b", target="END")],
        )
    )
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert [log.node_name for log in result.execution_logs] == ["a", "b"]
    assert [end[1] for end in recorder.ends] == ["a", "b"]
    assert recorder.ends[0][3] is None
    assert "ContractMismatchError" in str(recorder.ends[1][3])
    assert recorder.finished == [result]
    assert _NODE_META.get() is None
    assert _RUN_CONTEXT.get() is None and get_run_collector() is None


def test_invalid_initial_input_never_reaches_run_start() -> None:
    """Frozen order rejects invalid inputs before creating an audit row."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(_identity_definition())
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert recorder.started == recorder.finished == recorder.nodes == recorder.ends == []


def test_task_output_violation_finishes_failed_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Final output contract failures must close an already started audit run."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    original = registry._builder.build_graph

    def corrupt_result(*args: Any, **kwargs: Any) -> Any:
        built = original(*args, **kwargs)
        invoke = built.compiled_graph.invoke

        def invalid(*inner_args: Any, **inner_kwargs: Any) -> dict:
            final = invoke(*inner_args, **inner_kwargs)
            final["output"]["value"] = 1
            return final

        built.compiled_graph.invoke = invalid
        return built

    registry._compiled.clear()
    monkeypatch.setattr(registry._builder, "build_graph", corrupt_result)
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert len(recorder.started) == 1
    assert recorder.finished == [result]
    assert "value" in (result.error_message or "")


@pytest.mark.parametrize("failure", ["", "contract", "missing"])
def test_nested_lineage_and_parent_link_survive_child_failure(failure: str) -> None:
    """Capture the child identity before invocation so failures keep the link."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    child = make_definition(
        workflow_id="child",
        inputs=[dsl.FieldDef(key="child_name", type=dsl.FieldType.str)],
        nodes=[make_node("a", inputs={"value": 7 if failure == "contract" else {"ref": ["input", "child_name"]}})],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    if failure != "missing":
        registry.register_workflow(child)
    parent = _outer_def("parent", "child")
    parent.inputs = [dsl.FieldDef(key="name", type=dsl.FieldType.str)]
    parent.nodes[0].config["inputs_mapping"] = {"child_name": {"ref": ["input", "name"]}}
    registry.register_workflow(parent)
    result = registry.execute_workflow("parent", {"name": "Ada"})
    root = recorder.started[0]
    parent_end = next(end for end in recorder.ends if end[1] == "sub_1")
    assert parent_end[4].sub_run_id and parent_end[4].sub_run_id != root.run_id
    if failure != "missing":
        ctx = recorder.started[1]
        assert ctx.run_id == parent_end[4].sub_run_id
        assert ctx.root_run_id == root.run_id == ctx.parent_run_id
        assert ctx.trace_id == root.trace_id and ctx.trace_id
        assert ctx.parent_node_key == "sub_1"
        assert ctx.input_data == {"child_name": "Ada"}
        assert any(node[0] == ctx.run_id and node[1] == "a" for node in recorder.nodes)
    assert result.status == ("failed" if failure else "success")
    assert [log.node_name for log in result.execution_logs] == ["sub_1"]


def test_recorder_failure_logging_at_host_processor_boundary(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Host formatting cannot recover DB parameters from the safe exception report."""
    logger = structlog.wrap_logger(
        logging.getLogger("workflow.audit.test"),
        processors=[*get_structlog_processors(), structlog.processors.JSONRenderer()],
        wrapper_class=structlog.stdlib.BoundLogger,
    )
    monkeypatch.setattr(_audit, "logger", logger)
    registry = WorkflowRegistry(recorder=Recorder("start_node"))
    registry.register_workflow(make_definition())
    assert registry.execute_workflow("wf_test", {}).status == "success"
    assert "workflow_recorder_failed" in caplog.text
    assert "payload-canary-947" not in caplog.text
    assert "traceback" in caplog.text and "_check" in caplog.text
    assert _NODE_META.get() is None


def test_audit_metadata_is_invocation_private_and_not_a_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    """Callback enrichment reaches audit rows while public meta stays finished_at only."""
    original = ProbeNode.execute
    seen: list[NodeMeta] = []

    def execute(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        meta = _NODE_META.get()
        assert meta is not None
        seen.append(meta)
        meta.span_id = "private-span"
        meta.tokens = {"in": 2, "out": 3}
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", execute)
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            nodes=[
                make_node("a"),
                make_node(
                    "b",
                    {"observed": {"ref": ["nodes", "a", "meta"]}},
                    [dsl.FieldDef(key="observed", type=dsl.FieldType.object)],
                ),
            ],
            edges=[dsl.Edge(source="a", target="b"), dsl.Edge(source="b", target="END")],
            outputs=[dsl.FieldDef(key="observed", type=dsl.FieldType.object)],
            result_bindings={"b": {"observed": {"ref": ["nodes", "b", "outputs", "observed"]}}},
        )
    )
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    assert set(result.output["observed"]) == {"finished_at"}
    assert len(seen) == 2 and seen[0] is not seen[1]
    assert all(
        end[4].span_id == "private-span" and end[4].tokens == {"in": 2, "out": 3}
        for end in recorder.ends
        if end[1] in {"a", "b"}
    )
    assert _NODE_META.get() is None
