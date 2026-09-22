"""EXP-VARCHAN characterization tests: channel write paths under langgraph 1.2.11.

Freezes the measured behaviors recorded in api-exploration-1x.md group EXP-VARCHAN
(gates spec-p2 TC-P2-03, R-EXP): parallel writes to LastValue vs add-reducer vs
per-node private channels, extra="forbid" key filtering, and the node input form
handed to the frozen build_runnable template. Fully offline: no network, no LLM.
"""

import operator
from collections.abc import Mapping
from typing import Annotated, Any

import pytest
from langchain_core.runnables import RunnableLambda
from langgraph.errors import InvalidUpdateError
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, create_model

pytestmark = pytest.mark.integration


class _ForbidStateBase(BaseModel):
    """Base class mirroring create_state: extra='forbid', plain dict channels."""

    model_config = ConfigDict(extra="forbid")


def _make_forbid_state_model() -> type[BaseModel]:
    """Build a dynamic model shaped like create_state output (CONTRACT §4.10)."""
    return create_model(
        "ForbidWorkflowState",
        state__evidence=(Annotated[list, operator.add], []),
        state__latest=(str, ""),
        nodes__a__outputs=(dict, {}),
        nodes__a__meta=(dict, {}),
        nodes__b__outputs=(dict, {}),
        nodes__b__meta=(dict, {}),
        __base__=_ForbidStateBase,
    )


def _fanout_graph(model: type[BaseModel], node_a: Any, node_b: Any) -> Any:
    """Compile a two-node fan-out graph: START -> a -> END and START -> b -> END."""
    graph = StateGraph(model)
    graph.add_node("a", node_a)
    graph.add_node("b", node_b)
    graph.add_edge(START, "a")
    graph.add_edge(START, "b")
    graph.add_edge("a", END)
    graph.add_edge("b", END)
    return graph.compile()


def test_varchan_last_value_same_channel_parallel_write_conflicts() -> None:
    """Finding A: two same-superstep writers on one LastValue channel raise InvalidUpdateError."""
    model = _make_forbid_state_model()
    compiled = _fanout_graph(
        model,
        lambda s: {"state__latest": "A"},
        lambda s: {"state__latest": "B"},
    )
    with pytest.raises(InvalidUpdateError) as excinfo:
        compiled.invoke(
            {
                "state__evidence": [],
                "state__latest": "",
                "nodes__a__outputs": {},
                "nodes__a__meta": {},
                "nodes__b__outputs": {},
                "nodes__b__meta": {},
            }
        )
    assert "state__latest" in str(excinfo.value)


def test_varchan_add_reducer_and_private_node_channels_parallel_safe() -> None:
    """Finding D1: add-reducer accumulates both writers; each nodes__* channel survives."""
    model = _make_forbid_state_model()
    compiled = _fanout_graph(
        model,
        lambda s: {
            "state__evidence": ["a"],
            "state__latest": "A",
            "nodes__a__outputs": {"x": 1},
        },
        lambda s: {"state__evidence": ["b"], "nodes__b__outputs": {"y": 2}},
    )
    out = compiled.invoke(
        {
            "state__evidence": ["seed"],
            "state__latest": "",
            "nodes__a__outputs": {},
            "nodes__a__meta": {},
            "nodes__b__outputs": {},
            "nodes__b__meta": {},
        }
    )
    assert sorted(out["state__evidence"]) == ["a", "b", "seed"]
    assert out["state__latest"] == "A"
    assert out["nodes__a__outputs"] == {"x": 1}
    assert out["nodes__b__outputs"] == {"y": 2}


def test_varchan_private_node_channel_parallel_write_conflicts() -> None:
    """Finding D3: two same-superstep writers on one nodes__* channel raise InvalidUpdateError."""
    model = _make_forbid_state_model()
    compiled = _fanout_graph(
        model,
        lambda s: {"nodes__a__outputs": {"x": 1}},
        lambda s: {"nodes__a__outputs": {"x": 2}},
    )
    with pytest.raises(InvalidUpdateError) as excinfo:
        compiled.invoke(
            {
                "state__evidence": [],
                "state__latest": "",
                "nodes__a__outputs": {},
                "nodes__a__meta": {},
                "nodes__b__outputs": {},
                "nodes__b__meta": {},
            }
        )
    assert "nodes__a__outputs" in str(excinfo.value)


def test_varchan_extra_forbid_silently_drops_undeclared_keys() -> None:
    """Finding D2: extra='forbid' does NOT police channel writes; undeclared keys vanish.

    Both node-return keys and invoke-input keys outside the declared channels are
    silently dropped (no error, no warning) — same as EXP-G8 under extra='allow'.
    """
    model = _make_forbid_state_model()

    def node(state: Any) -> dict[str, Any]:
        return {"nodes__a__outputs": {"x": 1}, "undeclared_key": 1}

    compiled = _fanout_graph(model, node, lambda s: {"nodes__b__outputs": {"y": 2}})
    out = compiled.invoke(
        {
            "state__evidence": [],
            "state__latest": "",
            "nodes__a__outputs": {},
            "nodes__a__meta": {},
            "nodes__b__outputs": {},
            "nodes__b__meta": {},
            "junk": 1,
        }
    )
    assert "undeclared_key" not in out
    assert "junk" not in out
    assert out["nodes__a__outputs"] == {"x": 1}


def test_varchan_node_input_is_model_instance_but_dict_coercible() -> None:
    """Finding B: node input is the pydantic model instance, not a Mapping.

    The frozen build_runnable template types it `state: dict`; at runtime langgraph
    passes the state model (no .get / no subscript). ``dict(state)`` yields the
    channel map (BaseModel.__iter__ pairs), which is what VarPool normalization
    relies on. invoke() returns a plain dict and omits channels that never
    received a write (absent from input and from node returns) even when the
    model declares defaults for them.
    """
    model = _make_forbid_state_model()
    seen: dict[str, Any] = {}

    def probe(state: dict) -> dict[str, Any]:
        seen["type"] = type(state)
        seen["is_mapping"] = isinstance(state, Mapping)
        seen["dict_keys"] = sorted(dict(state).keys())
        return {"nodes__a__outputs": {"x": 1}}

    compiled = _fanout_graph(
        model, RunnableLambda(probe), lambda s: {"nodes__b__outputs": {"y": 2}}
    )
    out = compiled.invoke(
        {
            "state__evidence": [],
            "nodes__a__outputs": {},
            "nodes__b__outputs": {},
        }
    )
    assert seen["type"] is model
    assert seen["is_mapping"] is False
    assert seen["dict_keys"] == [
        "nodes__a__meta",
        "nodes__a__outputs",
        "nodes__b__meta",
        "nodes__b__outputs",
        "state__evidence",
        "state__latest",
    ]
    assert isinstance(out, dict)
    assert out["nodes__a__outputs"] == {"x": 1}
    assert out["nodes__b__outputs"] == {"y": 2}
    # Channels that never received a write are omitted from invoke() output.
    assert "nodes__a__meta" not in out
    assert "state__latest" not in out
