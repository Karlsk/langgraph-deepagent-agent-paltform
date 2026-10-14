"""Output bindings use the real shared runnable, resolver and field gate."""

from typing import Any
from unittest.mock import Mock

import pytest

from app.workflow._audit import _RUN_CONTEXT
from app.workflow.dsl import FieldDef
from app.workflow.models import ContractMismatchError, MissingRefError
from app.workflow.nodes.output_node import OutputNode
from app.workflow.ports import NodeDeps, RunContext

pytestmark = pytest.mark.unit


def test_runnable_resolves_original_types_templates_and_nested_values() -> None:
    """Quoted text, bool/int/list and recursive object values retain resolver semantics."""
    node = OutputNode(
        "out",
        {},
        inputs={
            "summary": {"ref": ["nodes", "source", "outputs", "text"]},
            "record": {"flag": {"ref": ["input", "flag"]}, "items": [{"ref": ["input", "count"]}]},
            "message": "count=${input.count}",
        },
        outputs=[
            FieldDef(key="summary"),
            FieldDef(
                key="record",
                type="object",
                fields=[FieldDef(key="flag", type="bool"), FieldDef(key="items", type="list")],
            ),
            FieldDef(key="message"),
        ],
    )
    result = node.build_runnable().invoke(
        {"input": {"flag": False, "count": 0}, "nodes__source__outputs": {"text": 'quoted "value"\nline'}}
    )
    assert result["nodes__out__outputs"] == {
        "summary": 'quoted "value"\nline',
        "record": {"flag": False, "items": [0]},
        "message": "count=0",
    }
    assert "output" not in result


def test_optional_binding_missing_ref_still_fails_and_default_is_not_filled() -> None:
    """Optional means a path can omit the provider, not that binding resolution can fail."""
    node = OutputNode(
        "out",
        {},
        inputs={"summary": {"ref": ["input", "missing"]}},
        outputs=[FieldDef(key="summary", required=False, default="fallback")],
    )
    with pytest.raises(MissingRefError):
        node.build_runnable().invoke({"input": {}})


@pytest.mark.parametrize(
    "field,value",
    [
        (FieldDef(key="value", type="list"), "wrong"),
        (FieldDef(key="value", type="object"), 1),
        (FieldDef(key="value", type="object", fields=[]), {"extra": 1}),
        (FieldDef(key="value", type="object", fields=[FieldDef(key="count", type="int")]), {"count": True}),
    ],
)
def test_shared_node_output_gate_rejects_bad_container_or_child(field: FieldDef, value: Any) -> None:
    """The real BaseNode gate checks container shape, extra fields and strict children."""
    node = OutputNode("out", {}, inputs={"value": value}, outputs=[field])
    with pytest.raises(ContractMismatchError):
        node.build_runnable().invoke({})


def test_json_binding_remains_an_unmodified_blackbox() -> None:
    """A JSON declaration imposes no object/container reinterpretation."""
    node = OutputNode(
        "out", {}, inputs={"value": {"ref": ["input", "data"]}}, outputs=[FieldDef(key="value", type="json")]
    )
    for value in (None, "text", [False, 0], {"unusual-name": [1]}):
        result = node.build_runnable().invoke({"input": {"data": value}})
        assert result["nodes__out__outputs"]["value"] == value


def test_output_uses_standard_node_audit_and_event_identity() -> None:
    """Output activations use the same paired recorder and events as business nodes."""
    recorder, sink = Mock(), Mock()
    node = OutputNode(
        "out",
        {},
        inputs={"summary": "ok"},
        outputs=[FieldDef(key="summary")],
        deps=NodeDeps(recorder=recorder, event_sink=sink),
    )
    context = _RUN_CONTEXT.set(RunContext(run_id="run", workflow_id="test", root_run_id="run"))
    try:
        node.build_runnable().invoke({})
    finally:
        _RUN_CONTEXT.reset(context)
    assert recorder.start_node.call_args.args[:3] == ("run", "out", "output")
    assert recorder.finish_node.call_args.args[2] == {"summary": "ok"}
    events = [call.args[0] for call in sink.emit.call_args_list]
    assert [event.type for event in events] == ["node_started", "node_finished"]
    assert events[0].execution_id == events[1].execution_id
    assert events[1].outputs == {"summary": "ok"} and events[1].status == "success"
