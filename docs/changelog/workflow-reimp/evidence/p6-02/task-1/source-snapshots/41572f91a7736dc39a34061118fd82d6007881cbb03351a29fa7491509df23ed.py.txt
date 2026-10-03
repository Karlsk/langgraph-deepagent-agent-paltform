"""Pure runtime field checks and task input normalization (CONTRACT §4.15)."""

from __future__ import annotations

from collections.abc import Mapping
from contextvars import ContextVar
from copy import deepcopy
from threading import Lock
from typing import Any, cast

from pydantic import BaseModel

from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
from app.workflow.models import WorkflowValidationError


class FieldError(BaseModel):
    """One runtime contract violation at a dotted field path."""

    field: str
    message: str
    code: str = "FIELD_INVALID"


def _check_value(
    field: FieldDef,
    value: Any,
    path: str,
    *,
    fill_defaults: bool,
) -> tuple[Any, list[FieldError]]:
    """Validate one present value, normalizing only declared object children."""
    field_type = field.type
    if field_type == FieldType.json:
        return value, []
    if field_type == FieldType.str:
        valid = isinstance(value, str)
    elif field_type == FieldType.int:
        valid = isinstance(value, int) and not isinstance(value, bool)
    elif field_type == FieldType.float:
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif field_type == FieldType.bool:
        valid = isinstance(value, bool)
    elif field_type == FieldType.list:
        valid = isinstance(value, list)
    else:
        valid = isinstance(value, Mapping)
    if not valid:
        return value, [FieldError(field=path, message=f"expects {field_type.value}, got {type(value).__name__}")]
    if field_type == FieldType.object and field.fields is not None:
        return _check_fields(field.fields, cast(Mapping[str, Any], value), f"{path}.", fill_defaults=fill_defaults)
    return value, []


def _check_fields(
    fields: list[FieldDef],
    values: Mapping[str, Any],
    prefix: str = "",
    *,
    fill_defaults: bool = True,
) -> tuple[dict[str, Any], list[FieldError]]:
    """Use identical presence/type/default rules for validation and normalization."""
    declared = {field.key: field for field in fields}
    resolved: dict[str, Any] = {}
    errors = [FieldError(field=f"{prefix}{key}", message="unexpected field") for key in values if key not in declared]
    for key, field in declared.items():
        path = f"{prefix}{key}"
        if key in values:
            value = values[key]
        elif field.required:
            errors.append(FieldError(field=path, message="required field is missing"))
            continue
        elif fill_defaults and field.default is not None:
            value = deepcopy(field.default)
        else:
            continue
        normalized, field_errors = _check_value(field, value, path, fill_defaults=fill_defaults)
        errors.extend(field_errors)
        resolved[key] = normalized
    return resolved, sorted(errors, key=lambda error: error.field)


def validate_inputs(defn: WorkflowDefinition, payload: dict) -> list[FieldError]:
    """Pure task input check, including optional defaults without changing payload."""
    _, errors = _check_fields(defn.inputs, payload)
    return errors


def validate_outputs(defn: WorkflowDefinition, output: dict) -> list[FieldError]:
    """Pure check of declared workflow output fields and nested object fields."""
    _, errors = _check_fields(defn.outputs, output, fill_defaults=False)
    return errors


def _normalize_task_inputs(defn: WorkflowDefinition, payload: dict) -> dict[str, Any]:
    """Return detached, validated task inputs with optional defaults filled."""
    normalized, errors = _check_fields(defn.inputs, payload)
    if errors:
        detail = "; ".join(f"{error.field}: {error.message}" for error in errors)
        missing = [error.field for error in errors if error.message == "required field is missing"]
        if missing:
            detail = f"missing required input keys: {missing}; {detail}"
        raise WorkflowValidationError(f"workflow '{defn.workflow_id}': invalid task inputs: {detail}")
    return deepcopy(normalized)


class _AnswerCollector:
    """Run-local completion sequence shared only by that run's graph workers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._sequence = 0
        self._last: tuple[int, str, Any] | None = None

    def record(self, node_key: str, value: Any) -> None:
        with self._lock:
            self._sequence += 1
            self._last = (self._sequence, node_key, deepcopy(value))

    def snapshot(self, output: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            return {"output": deepcopy(output), "answer_completions": [deepcopy(self._last)] if self._last else []}


_ANSWER_COLLECTOR: ContextVar[_AnswerCollector | None] = ContextVar("workflow_answer_collector", default=None)


def extract_answer(defn: WorkflowDefinition, pool_snapshot: dict) -> str:
    """Extract the explicit field or last actual marked completion, without fallback."""
    if any(field.key == "answer" for field in defn.outputs):
        value = pool_snapshot.get("output", {}).get("answer")
    else:
        marked = {node.key for node in defn.nodes if node.is_answer and node.type in {"llm", "react"}}
        completions = [record for record in pool_snapshot.get("answer_completions", []) if record[1] in marked]
        value = max(completions, key=lambda record: record[0])[2] if completions else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("chat Answer must be nonempty text")
    return value
