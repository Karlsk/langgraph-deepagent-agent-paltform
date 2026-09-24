"""Dynamic state model for the workflow engine (spec-p2 TC-P2-03, CONTRACT §4.10).

``create_state`` synthesizes the LangGraph channel set of one workflow
definition: five top-level LastValue channels, one private outputs/meta pair
per node (V-06 write guard, EXP-VARCHAN channel evidence) and one channel per
restricted state variable (V-19). The channel set is frozen at construction
time via ``extra="forbid"``. Loop cursor channels (V-16) and the add-reducer
override of a parallel loop's body channels (§4.10, EXP-SEND-2) are part of the
same construction.

Dependency red-line: this module imports ONLY pydantic, stdlib, and
app.workflow.dsl.
"""

from __future__ import annotations

import operator
from copy import deepcopy
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, create_model

from app.workflow.dsl import FieldType, StateVar, WorkflowDefinition

# Loose containers pass through untouched; scalars keep their declared type.
_SCALAR_TYPES: dict[FieldType, Any] = {
    FieldType.str: str,
    FieldType.int: int,
    FieldType.float: float,
    FieldType.bool: bool,
    FieldType.json: Any,
    FieldType.list: list,
    FieldType.object: Any,
}


def _merge_output(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    """Merge-reducer for the ``output`` channel (V-23).

    Terminal nodes each project their own subset of the workflow outputs, so
    the channel combines partial writes instead of last-write-wins.
    """
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class _ChannelState(BaseModel):
    """Base for generated state models: the channel set is frozen (extra=forbid)."""

    model_config = ConfigDict(extra="forbid")


# AD-11: pydantic's Field() overloads advertise the default's type instead of
# FieldInfo, so the (annotation, FieldInfo) pairs are typed as tuple[Any, Any].
_ChannelDef = tuple[Any, Any]


def _state_var_channel(var: StateVar) -> _ChannelDef:
    """Build one state-var channel: reducer=add -> append-only list, else LastValue.

    add-reducer values are lists by contract ("单元素追加"), so a non-list
    default is wrapped into a one-element list and ``None`` becomes empty.
    """
    default = deepcopy(var.default)
    if var.reducer == "add":
        if default is None:
            default = []
        elif not isinstance(default, list):
            default = [default]
        return (
            Annotated[list, operator.add],
            Field(default_factory=lambda value=default: deepcopy(value)),
        )
    return (
        _SCALAR_TYPES[var.type],
        Field(default_factory=lambda value=default: deepcopy(value)),
    )


def _append_channel() -> _ChannelDef:
    """Append-only channel: every writer adds its own entry instead of replacing."""
    return (Annotated[list, operator.add], Field(default_factory=list))


def _cursor_channel(key: str) -> str:
    """Private cursor channel of a loop node (V-16).

    The literal is mirrored by ``LoopNode.cursor_channel``;
    ``tests/unit/workflow/test_loop_node.py`` is the drift gate.
    """
    return f"loop__{key}__cursor"


def parallel_body_members(defn: WorkflowDefinition) -> set[str]:
    """Node keys whose channels become append-only lists (§4.10, EXP-SEND-2).

    Exactly the body members of a ``parallel: true`` loop: N Send instances of
    one member write its channel in the same super-step, which a LastValue
    channel rejects with ``InvalidUpdateError``. Tolerant of a malformed config
    on purpose — ``LoopConfig`` owns the loud failure.
    """
    members: set[str] = set()
    for node in defn.nodes:
        config = node.config if node.type == "loop" else {}
        body = config.get("body")
        if config.get("parallel") is True and isinstance(body, list):
            members.update(key for key in body if isinstance(key, str))
    return members


def create_state(defn: WorkflowDefinition) -> type[BaseModel]:
    """Synthesize the v2 state model for one workflow definition (CONTRACT §4.10).

    Top-level LastValue channels: ``sys`` / ``input`` / ``config`` / ``secrets``
    / ``output`` plus ``state__{var}`` per declared state variable
    (``reducer=add`` -> ``Annotated[list, operator.add]``, ``reducer=last`` ->
    LastValue). Per node: ``nodes__{key}__outputs`` and ``nodes__{key}__meta``,
    each defaulting to a fresh dict per instance — except for the body members
    of a ``parallel: true`` loop, whose pair becomes
    ``Annotated[list, operator.add]`` (§4.10: every Send instance appends its
    ``{"iteration_index", "outputs"}`` entry in the same super-step, which a
    LastValue channel rejects — EXP-SEND-2). Per loop node: the private cursor
    channel ``loop__{key}__cursor`` (V-16).

    ``nodes__{loop}__outputs`` stays a plain LastValue dict instead of §4.10's
    add-reducer wording: a loop has exactly one writer of ``collected`` per
    super-step — its cursor, or its finalize node in the parallel form — which
    rewrites the whole list. That keeps the V-11 shape, the
    ``nodes.<loop>.outputs.collected`` ref path (V-08) and the V-23 terminal
    projection — which reads a single channel update — all true at once.

    Returns:
        A ``WorkflowState`` pydantic model whose field set is the channel set.
    """
    fields: dict[str, _ChannelDef] = {
        "sys": (dict[str, Any], Field(default_factory=dict)),
        "input": (dict[str, Any], Field(default_factory=dict)),
        "config": (dict[str, Any], Field(default_factory=dict)),
        "secrets": (dict[str, Any], Field(default_factory=dict)),
        "output": (Annotated[dict[str, Any], _merge_output], Field(default_factory=dict)),
    }
    for name, var in defn.state.items():
        fields[f"state__{name}"] = _state_var_channel(var)
    parallel_bodies = parallel_body_members(defn)
    for node in defn.nodes:
        if node.key in parallel_bodies:
            fields[f"nodes__{node.key}__outputs"] = _append_channel()
            fields[f"nodes__{node.key}__meta"] = _append_channel()
        else:
            fields[f"nodes__{node.key}__outputs"] = (dict[str, Any], Field(default_factory=dict))
            fields[f"nodes__{node.key}__meta"] = (dict[str, Any], Field(default_factory=dict))
        if node.type == "loop":
            fields[_cursor_channel(node.key)] = (dict[str, Any], Field(default_factory=dict))
    # AD-11: create_model's typed overloads cannot express dynamic **kwargs;
    # minimal, localized pyright relaxation on this single call.
    return create_model(  # pyright: ignore[reportCallIssue]
        "WorkflowState",
        **fields,  # pyright: ignore[reportArgumentType]
        __base__=_ChannelState,
    )
