"""Unit tests for app/workflow/state.py (spec-p2 TC-P2-03, CONTRACT §4.10).

Covers create_state: the frozen channel set, per-node private channels and the
v2.1.0 state-var channels (add-reducer / last). Loop and parallel-loop channel
overrides land with TC-P2-09/12 (EXP-LOOPCYCLE / EXP-SEND). Zero network / zero
LLM / zero external services.
"""

import operator

import pytest
from pydantic import ValidationError

from app.workflow.dsl import (
    Edge,
    FieldDef,
    Node,
    StateVar,
    WorkflowDefinition,
)
from app.workflow.state import create_state

pytestmark = pytest.mark.unit


def _defn(**overrides: object) -> WorkflowDefinition:
    payload: dict = {
        "workflow_id": "wf-1",
        "entry_point": "first",
        "inputs": [FieldDef(key="question", type="str", required=False, default="q")],
        "nodes": [
            Node(key="first", type="probe", outputs=[FieldDef(key="answer", type="str")]),
            Node(key="second", type="probe"),
        ],
        "edges": [Edge(source="first", target="second"), Edge(source="second", target="END")],
    }
    payload.update(overrides)
    return WorkflowDefinition(**payload)  # pyright: ignore[reportArgumentType]


class TestCreateState:
    def test_declares_top_level_and_per_node_channels(self) -> None:
        state = create_state(_defn())
        fields = state.model_fields
        for channel in ("sys", "input", "config", "secrets", "output"):
            assert channel in fields
        for key in ("first", "second"):
            assert f"nodes__{key}__outputs" in fields
            assert f"nodes__{key}__meta" in fields

    def test_node_channels_default_to_fresh_dicts(self) -> None:
        state = create_state(_defn())
        one = state()
        two = state()
        one.nodes__first__outputs["x"] = 1  # pyright: ignore[reportAttributeAccessIssue]
        assert two.nodes__first__outputs == {}  # pyright: ignore[reportAttributeAccessIssue]

    def test_state_vars_get_dedicated_channels(self) -> None:
        defn = _defn(
            state={
                "evidence": StateVar(type="list", default=[], reducer="add"),
                "latest": StateVar(type="str", default="seed", reducer="last"),
            }
        )
        state = create_state(defn)
        fields = state.model_fields
        assert "state__evidence" in fields
        assert "state__latest" in fields
        assert operator.add in (fields["state__evidence"].metadata or [])
        instance = state()
        assert instance.state__latest == "seed"  # pyright: ignore[reportAttributeAccessIssue]

    def test_extra_forbid_freezes_the_channel_set(self) -> None:
        state = create_state(_defn())
        with pytest.raises(ValidationError):
            state(undeclared_channel={"x": 1})  # pyright: ignore[reportCallIssue]
