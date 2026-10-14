"""Unit tests for app/workflow/nodes/base.py (spec-p2 TC-P2-03, CONTRACT §4.7).

Covers the frozen BaseNode contract, the single build_runnable template and the
single-point _validate_outputs_contract gate. V-15: nodes hold no cross-run
mutable instance state, so execution logs reach the run collector only.
Zero network / zero LLM / zero external services.
"""

from typing import Any, override

import pytest
from langchain_core.runnables import Runnable

from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import ContractMismatchError, ExecutionLog
from app.workflow.nodes.base import (
    BaseNode,
    RunLogCollectorLike,
    _validate_outputs_contract,
    get_run_collector,
    set_run_collector,
)
from app.workflow.ports import NodeDeps, NodeMeta, RunContext, RunEvent
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


class FakeNode(BaseNode):
    """Minimal concrete node driving the frozen template."""

    def __init__(
        self,
        *,
        key: str = "probe",
        outputs: list[FieldDef] | None = None,
        out: dict[str, Any] | None = None,
        error: Exception | None = None,
    ) -> None:
        """Store canned outputs/error and bind the frozen-template identity."""
        super().__init__(key, "fake", {}, outputs)
        self._out = out if out is not None else {}
        self._error = error
        self.seen_pool: VarPool | None = None

    @override
    def validate_config(self) -> None:
        """Nothing to validate for the fake."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        self.seen_pool = pool
        if self._error is not None:
            raise self._error
        return dict(self._out)


class WritingNode(FakeNode):
    """Fake node that also collects one write through the pool inside execute."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        self.seen_pool = pool
        pool.set("from_execute", True)
        return dict(self._out)


class FakeCollector:
    """Duck-typed run-level collector recording added logs."""

    def __init__(self) -> None:
        """Open an empty log list."""
        self.logs: list[ExecutionLog] = []

    def add(self, log: ExecutionLog) -> None:
        self.logs.append(log)


def _make_log(node_name: str = "probe") -> ExecutionLog:
    return ExecutionLog(
        node_name=node_name,
        node_type="fake",
        input_data={},
        output_data={},
        execution_time_ms=1.0,
    )


def _state(key: str = "probe") -> dict[str, Any]:
    return {
        "sys": {"trace_id": "tr-1", "run_id": "rn-1"},
        "input": {},
        "nodes__" + key + "__outputs": {},
        "nodes__" + key + "__meta": {},
    }


def _run(node: FakeNode) -> dict[str, Any]:
    runnable = node.build_runnable()
    return runnable.invoke(_state(node.key))


class TestFrozenContract:
    def test_base_node_is_abstract(self) -> None:
        with pytest.raises(TypeError):
            BaseNode("probe", "fake", {})  # type: ignore[abstract]

    def test_init_stores_identity_and_defaults(self) -> None:
        config: dict[str, Any] = {"k": "v"}
        node = FakeNode(key="probe", outputs=None)
        node.config = config
        assert node.key == "probe"
        assert node.node_type == "fake"
        assert node.outputs == []
        assert node.deps is None

    def test_validate_config_returns_none(self) -> None:
        node = FakeNode()
        assert node.validate_config() is None


class TestBuildRunnableTemplate:
    def test_returns_runnable_and_writes_outputs_plus_meta(self) -> None:
        node = FakeNode(outputs=[FieldDef(key="answer", type=FieldType.str)], out={"answer": "hi"})
        runnable = node.build_runnable()
        assert isinstance(runnable, Runnable)
        result = _run(node)
        assert result["nodes__probe__outputs"] == {"answer": "hi"}
        assert result["nodes__probe__meta"]["finished_at"]
        assert "sys" not in result
        assert "input" not in result

    def test_execute_receives_pool_with_writer_identity(self) -> None:
        node = WritingNode(outputs=[])
        result = _run(node)
        assert isinstance(node.seen_pool, VarPool)
        assert node.seen_pool.snapshot()["nodes__probe__outputs"] == {}
        node.seen_pool.set("after", True)
        assert node.seen_pool.drain() == {"nodes__probe__outputs": {"after": True}}
        assert result["nodes__probe__outputs"] == {}  # execute return is the complete contract-gated output

    def test_execute_exception_propagates(self) -> None:
        node = FakeNode(error=RuntimeError("boom"))
        with pytest.raises(RuntimeError, match="boom"):
            _run(node)

    def test_contract_mismatch_escapes_before_any_write(self) -> None:
        node = FakeNode(
            outputs=[FieldDef(key="answer", type=FieldType.str)],
            out={"answer": "hi", "sneaky": 1},
        )
        with pytest.raises(ContractMismatchError):
            _run(node)


class TestValidateOutputsContract:
    def test_empty_contract_is_exempt(self) -> None:
        node = FakeNode(outputs=[])
        _validate_outputs_contract(node, {"anything": 1, "else": None})

    @pytest.mark.parametrize(
        ("declared", "value"),
        [
            (FieldType.str, 1),
            (FieldType.int, "x"),
            (FieldType.int, True),
            (FieldType.float, "x"),
            (FieldType.float, True),
            (FieldType.bool, 1),
        ],
    )
    def test_strict_scalars_reject_wrong_types(self, declared: FieldType, value: Any) -> None:
        node = FakeNode(outputs=[FieldDef(key="v", type=declared)])
        with pytest.raises(ContractMismatchError):
            _validate_outputs_contract(node, {"v": value})

    @pytest.mark.parametrize(
        ("declared", "value"),
        [
            (FieldType.str, "x"),
            (FieldType.int, 3),
            (FieldType.float, 1.5),
            (FieldType.float, 2),
            (FieldType.bool, False),
        ],
    )
    def test_strict_scalars_accept_matching_types(self, declared: FieldType, value: Any) -> None:
        node = FakeNode(outputs=[FieldDef(key="v", type=declared)])
        _validate_outputs_contract(node, {"v": value})

    @pytest.mark.parametrize("declared", [FieldType.list, FieldType.json])
    def test_loose_types_check_presence_only(self, declared: FieldType) -> None:
        node = FakeNode(outputs=[FieldDef(key="v", type=declared)])
        if declared is FieldType.json:
            _validate_outputs_contract(node, {"v": "not-even-a-container"})
        else:
            with pytest.raises(ContractMismatchError):
                _validate_outputs_contract(node, {"v": "not-even-a-container"})
        with pytest.raises(ContractMismatchError):
            _validate_outputs_contract(node, {})

    def test_object_without_declared_fields_is_black_box(self) -> None:
        node = FakeNode(outputs=[FieldDef(key="v", type=FieldType.object)])
        with pytest.raises(ContractMismatchError):
            _validate_outputs_contract(node, {"v": "anything-goes"})
        _validate_outputs_contract(node, {"v": {"unknown": True}})

    def test_object_verifies_declared_subkeys(self) -> None:
        node = FakeNode(
            outputs=[
                FieldDef(
                    key="tokens",
                    type=FieldType.object,
                    fields=[
                        FieldDef(key="in", type=FieldType.int),
                        FieldDef(key="out", type=FieldType.int),
                    ],
                )
            ]
        )
        with pytest.raises(ContractMismatchError, match="tokens.extra"):
            _validate_outputs_contract(node, {"tokens": {"in": 1, "out": 2, "extra": True}})
        with pytest.raises(ContractMismatchError) as missing:
            _validate_outputs_contract(node, {"tokens": {"in": 1}})
        assert "out" in str(missing.value)
        with pytest.raises(ContractMismatchError):
            _validate_outputs_contract(node, {"tokens": {"in": 1, "out": "two"}})

    def test_missing_required_key_is_listed(self) -> None:
        node = FakeNode(
            outputs=[FieldDef(key="a", type=FieldType.int), FieldDef(key="b", type=FieldType.str)],
        )
        with pytest.raises(ContractMismatchError) as excinfo:
            _validate_outputs_contract(node, {"a": 1})
        assert "b" in str(excinfo.value)

    def test_optional_key_may_be_omitted(self) -> None:
        node = FakeNode(
            outputs=[
                FieldDef(key="a", type=FieldType.int),
                FieldDef(key="b", type=FieldType.str, required=False),
            ],
        )
        _validate_outputs_contract(node, {"a": 1})

    def test_extra_key_is_listed(self) -> None:
        node = FakeNode(outputs=[FieldDef(key="a", type=FieldType.int)])
        with pytest.raises(ContractMismatchError) as excinfo:
            _validate_outputs_contract(node, {"a": 1, "zz": 2})
        assert "zz" in str(excinfo.value)

    def test_mixed_violation_lists_both_sides(self) -> None:
        node = FakeNode(
            outputs=[FieldDef(key="a", type=FieldType.int), FieldDef(key="b", type=FieldType.str)],
        )
        with pytest.raises(ContractMismatchError) as excinfo:
            _validate_outputs_contract(node, {"a": 1, "zz": 2})
        message = str(excinfo.value)
        assert "b" in message
        assert "zz" in message


class TestRunCollector:
    def test_log_execution_reaches_collector_only(self) -> None:
        collector = FakeCollector()
        set_run_collector(collector)
        try:
            node = FakeNode()
            log = _make_log()
            node.log_execution(log)
        finally:
            set_run_collector(None)
        assert collector.logs == [log]
        assert not hasattr(node, "_execution_history")

    def test_collector_token_reset_restores_default(self) -> None:
        assert get_run_collector() is None
        collector = FakeCollector()
        token = set_run_collector(collector)
        assert get_run_collector() is collector
        reset = set_run_collector(None)
        del token, reset
        assert get_run_collector() is None

    def test_runtime_checkable_protocol(self) -> None:
        assert isinstance(FakeCollector(), RunLogCollectorLike)

        class NotACollector:
            pass

        assert not isinstance(NotACollector(), RunLogCollectorLike)


class TestPorts:
    def test_node_deps_defaults_are_all_none(self) -> None:
        deps = NodeDeps()
        assert deps.chat_model_factory is None
        assert deps.workflow_runner is None
        assert deps.tool_resolver is None
        assert deps.recorder is None
        assert deps.event_sink is None
        assert deps.callbacks is None
        assert deps.neo4j is None

    def test_run_context_fills_frozen_defaults(self) -> None:
        ctx = RunContext(run_id="rn-1", workflow_id="wf-1")
        assert ctx.workflow_version == 1
        assert ctx.kind == "task"
        assert ctx.mode == "release"
        assert ctx.trigger == "api"
        assert ctx.root_run_id == ""
        assert ctx.parent_run_id is None
        assert ctx.trace_id == ""

    def test_node_meta_and_run_event_defaults(self) -> None:
        meta = NodeMeta()
        assert meta.attempt == 1
        assert meta.iteration_index is None
        assert meta.tokens is None
        event = RunEvent(type="node_started", run_id="rn-1")
        assert event.node_key is None
        assert event.duration_ms is None


def test_empty_outputs_replace_previous_optional_value() -> None:
    """An empty return publishes a complete replacement, including fresh metadata."""
    node = FakeNode(outputs=[FieldDef(key="optional", required=False)], out={"optional": "old"})
    runnable = node.build_runnable()
    state = _state()
    state.update(runnable.invoke(state))
    node._out = {}
    state["nodes__probe__meta"]["old"] = True
    state.update(runnable.invoke(state))
    assert state["nodes__probe__outputs"] == {}
    assert set(state["nodes__probe__meta"]) == {"finished_at"}
