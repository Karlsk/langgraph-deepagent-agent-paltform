"""Pure nesting and input-mapping rules for versioned subworkflows."""

from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic as _monotonic
from threading import Event
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
from app.workflow.models import NestedWorkflowError, WorkflowRuleError

MAX_DEPTH = 3
_DEADLINE: ContextVar[float | None] = ContextVar("workflow_subworkflow_deadline", default=None)


_DEADLINE_OBSERVED: ContextVar[Event | None] = ContextVar("workflow_deadline_observed", default=None)


@contextmanager
def _deadline_scope(timeout: int) -> Iterator[None]:
    """Bound one child call without renewing an earlier ancestor deadline."""
    candidate = _monotonic() + timeout
    outer = _DEADLINE.get()
    token = _DEADLINE.set(candidate if outer is None else min(candidate, outer))
    try:
        _check_deadline()
        yield
        _check_deadline()
    except Exception:
        # Observe the still-active child/root deadline without replacing its error.
        if _DEADLINE_OBSERVED.get() is not None:
            try:
                _check_deadline()
            except NestedWorkflowError:
                pass
        raise
    finally:
        _DEADLINE.reset(token)


def _check_deadline() -> None:
    """Reject further work/publication; synchronous work is never interrupted."""
    deadline = _DEADLINE.get()
    if deadline is not None and _monotonic() >= deadline:
        observed = _DEADLINE_OBSERVED.get()
        if observed is not None:
            observed.set()
        raise NestedWorkflowError("subworkflow execution deadline exceeded")


class SubWorkflowNodeConfig(BaseModel):
    """Pure subworkflow config shared by save validation and the execution node."""

    model_config = ConfigDict(extra="forbid")

    workflow_id: str
    version: int | None = Field(default=None, strict=True, ge=1)
    inputs_mapping: dict[str, Any]
    timeout: int = Field(default=600, strict=True, gt=0)

    @field_validator("workflow_id")
    @classmethod
    def _validate_workflow_id(cls, value: str) -> str:
        stripped = value.strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", stripped):
            raise ValueError("SubWorkflowNodeConfig.workflow_id must match [A-Za-z0-9_-]{1,64}")
        return stripped


def check_nesting_kind(parent_kind: str, child_kind: str) -> None:
    """Only task workflows may be called from another workflow."""
    if child_kind == "chat":
        raise WorkflowRuleError("子工作流必须为 task")


def check_cycle(references: dict[str, set[str]]) -> list[str]:
    """Return workflow IDs that belong to a reference cycle in stable order."""
    next_index = 0
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycle_members: set[str] = set()

    def visit(workflow_id: str) -> None:
        nonlocal next_index
        indices[workflow_id] = next_index
        lowlinks[workflow_id] = next_index
        next_index += 1
        stack.append(workflow_id)
        on_stack.add(workflow_id)
        for child_id in sorted(references.get(workflow_id, ())):
            if child_id not in indices:
                visit(child_id)
                lowlinks[workflow_id] = min(lowlinks[workflow_id], lowlinks[child_id])
            elif child_id in on_stack:
                lowlinks[workflow_id] = min(lowlinks[workflow_id], indices[child_id])
        if lowlinks[workflow_id] == indices[workflow_id]:
            component: list[str] = []
            while stack:
                member = stack.pop()
                on_stack.remove(member)
                component.append(member)
                if member == workflow_id:
                    break
            if len(component) > 1 or workflow_id in references.get(workflow_id, ()):
                cycle_members.update(component)

    for workflow_id in sorted(set(references) | {child for children in references.values() for child in children}):
        if workflow_id not in indices:
            visit(workflow_id)
    return sorted(cycle_members)


def check_depth(references: dict[str, set[str]], max_depth: int) -> list[str]:
    """Return nodes beyond the root-counted depth limit in stable order."""
    if max_depth < 1:
        raise ValueError("max_depth must be positive")
    nodes = set(references) | {child for children in references.values() for child in children}
    children = {child for descendants in references.values() for child in descendants}
    roots = sorted(nodes - children)
    exceeded: set[str] = set()

    def visit(workflow_id: str, depth: int, path: frozenset[str]) -> None:
        if workflow_id in path:
            return  # cycle is a separate violation; do not recurse around it
        if depth > max_depth:
            exceeded.add(workflow_id)
            return
        for child_id in sorted(references.get(workflow_id, ())):
            visit(child_id, depth + 1, path | {workflow_id})

    for root_id in roots:
        visit(root_id, 1, frozenset())
    return sorted(exceeded)


def validate_inputs_mapping(mapping: dict[str, Any], child_inputs: list[FieldDef]) -> list[str]:
    """Check child input keys and types known without resolving parent references."""
    declared = {field.key: field for field in child_inputs}
    errors = [f"{key} is missing" for key, field in declared.items() if field.required and key not in mapping]
    errors.extend(f"{key} is unexpected" for key in sorted(mapping.keys() - declared.keys()))
    for key, value in mapping.items():
        field = declared.get(key)
        if field is not None and not _is_static_type_compatible(value, field.type):
            errors.append(f"{key} expects {field.type.value}, got {type(value).__name__}")
    return errors


def _is_static_type_compatible(value: Any, field_type: FieldType) -> bool:
    """A direct ref is checked against its source type by check_refs later."""
    if isinstance(value, dict) and set(value) == {"ref"}:
        return True
    if field_type is FieldType.str:
        return isinstance(value, str)
    if field_type is FieldType.int:
        return isinstance(value, int) and not isinstance(value, bool)
    if field_type is FieldType.float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if field_type is FieldType.bool:
        return isinstance(value, bool)
    if field_type is FieldType.list:
        return isinstance(value, list)
    if field_type is FieldType.object:
        return isinstance(value, dict)
    return True  # json accepts any literal shape


def _version_paths(
    root: WorkflowDefinition,
    versions: dict[str, dict[int, WorkflowDefinition]],
    max_depth: int,
) -> list[tuple[tuple[str, int], ...]]:
    """Walk each pinned version path, retaining its first invalid terminal edge."""
    paths: list[tuple[tuple[str, int], ...]] = []

    def visit(defn: WorkflowDefinition, path: tuple[tuple[str, int], ...]) -> None:
        children = sorted(
            (node for node in defn.nodes if node.type == "subworkflow"),
            key=lambda node: node.key,
        )
        if not children:
            paths.append(path)
            return
        for node in children:
            child_id = node.config.get("workflow_id")
            pin = node.config.get("version")
            if not isinstance(child_id, str) or not isinstance(pin, int) or isinstance(pin, bool):
                paths.append(path)
                continue
            child_path = (*path, (child_id, pin))
            if child_id in {workflow_id for workflow_id, _ in path} or len(child_path) > max_depth:
                paths.append(child_path)
                continue
            child = versions.get(child_id, {}).get(pin)
            if child is None:
                paths.append(child_path)
                continue
            visit(child, child_path)

    visit(root, ((root.workflow_id, root.version),))
    return paths
