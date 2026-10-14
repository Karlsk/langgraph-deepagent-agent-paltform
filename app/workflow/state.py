"""Dynamic state model for the workflow engine (spec-p2 TC-P2-03, CONTRACT §4.10).

``create_state`` synthesizes the LangGraph channel set of one workflow
definition: four bootstrap LastValue channels plus merged workflow output,
one private outputs/meta pair
per node (V-06 write guard, EXP-VARCHAN channel evidence) and one channel per
restricted state variable (V-19). The channel set is frozen at construction
time via ``extra="forbid"``. Each loop owns a private cursor; parallel loops
also own a private append channel for completed instances. Body outputs/meta
remain dictionaries inside isolated child graphs.

Dependency red-line: this module imports ONLY pydantic, stdlib, and
app.workflow.dsl / loop_config.
"""

from __future__ import annotations

import operator
from copy import deepcopy
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, create_model

from app.workflow.dsl import FieldType, StateVar, WorkflowDefinition
from app.workflow.loop_config import _parsed_loop_configs
from app.workflow.models import ContractMismatchError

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


def _merge_output(
    left: dict[str, Any] | None,
    right: dict[str, Any] | list[Any] | None,
) -> dict[str, Any]:
    """Merge-reducer for the ``output`` channel (V-23).

    Terminal nodes each project their own subset of the workflow outputs, so
    the channel replaces each provider-owned key set, preserving other owners.
    Private [owned_keys, values] writes use built-in lists so pending checkpoint
    serialization preserves their shape; the stored channel is always a dict.
    """
    merged = dict(left or {})
    if isinstance(right, list):
        owned, values = right
        for key in owned:
            merged.pop(key, None)
        merged.update(values)
    else:
        merged.update(right or {})
    return merged


def _merge_task_output(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    """Merge only disjoint formal contributions; reject duplicate writes even if equal."""
    if not isinstance(right, (dict, type(None))):
        raise ContractMismatchError("formal task output contribution must be a dictionary")
    previous, contribution = left or {}, right or {}
    duplicates = sorted(previous.keys() & contribution.keys())
    if duplicates:
        raise ContractMismatchError(f"formal task output has duplicate writes: {duplicates}")
    return deepcopy(previous | contribution)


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
    """Node keys executed in isolated parallel children, not the parent graph.

    The compiler uses membership to omit their executable parent nodes.
    All node channels retain the ordinary dictionary contract.
    """
    return {key for config in _parsed_loop_configs(defn).values() if config.parallel for key in config.body}


def create_state(defn: WorkflowDefinition) -> type[BaseModel]:
    """Synthesize the v2 state model for one workflow definition (CONTRACT §4.10).

    Bootstrap LastValue channels: ``sys`` / ``input`` / ``config`` / ``secrets``;
    ``output`` merges terminal fields. Add ``state__{var}`` per declared state variable
    (``reducer=add`` -> ``Annotated[list, operator.add]``, ``reducer=last`` ->
    LastValue). Per node: ``nodes__{key}__outputs`` and ``nodes__{key}__meta``,
    each defaulting to a fresh dictionary. Loop cursors use LastValue dicts;
    parallel completed instances append to ``loop__{key}__entries`` only.
    The loop's outputs remain a LastValue dictionary: cursor/finalize publishes
    the complete collected list once per boundary, never appending it twice.

    Returns:
        A ``WorkflowState`` pydantic model whose field set is the channel set.
    """
    fields: dict[str, _ChannelDef] = {
        "sys": (dict[str, Any], Field(default_factory=dict)),
        "input": (dict[str, Any], Field(default_factory=dict)),
        "config": (dict[str, Any], Field(default_factory=dict)),
        "secrets": (dict[str, Any], Field(default_factory=dict)),
        "output": (
            Annotated[dict[str, Any], _merge_task_output if defn.kind == "task" else _merge_output],
            Field(default_factory=dict),
        ),
    }
    loops = _parsed_loop_configs(defn)
    for name, var in defn.state.items():
        fields[f"state__{name}"] = _state_var_channel(var)
    for node in defn.nodes:
        fields[f"nodes__{node.key}__outputs"] = (dict[str, Any], Field(default_factory=dict))
        fields[f"nodes__{node.key}__meta"] = (dict[str, Any], Field(default_factory=dict))
        if node.type == "loop":
            fields[_cursor_channel(node.key)] = (dict[str, Any], Field(default_factory=dict))
            if node.key in loops and loops[node.key].parallel:
                fields[f"loop__{node.key}__entries"] = _append_channel()
    # AD-11: create_model's typed overloads cannot express dynamic **kwargs;
    # minimal, localized pyright relaxation on this single call.
    return create_model(  # pyright: ignore[reportCallIssue]
        "WorkflowState",
        **fields,  # pyright: ignore[reportArgumentType]
        __base__=_ChannelState,
    )
