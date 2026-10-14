"""Runtime task field contracts (TC-P5-01)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from app.workflow.dsl import FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.models import WorkflowValidationError
from app.workflow.outputs_contract import (
    FieldError,
    _normalize_task_inputs,
    validate_inputs,
    validate_outputs,
    validate_field_values,
)

pytestmark = pytest.mark.unit


def _definition(*, inputs: list[FieldDef] | None = None, outputs: list[FieldDef] | None = None) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="fields",
        entry_point="start",
        nodes=[Node(key="start", type="probe")],
        inputs=inputs or [],
        outputs=outputs or [],
    )


def test_required_default_still_requires_explicit_input() -> None:
    """Required presence wins over a declared fallback value."""
    defn = _definition(inputs=[FieldDef(key="name", required=True, default="anonymous")])

    assert validate_inputs(defn, {}) == [FieldError(field="name", message="required field is missing")]
    with pytest.raises(WorkflowValidationError, match="name"):
        _normalize_task_inputs(defn, {})


def test_optional_nested_defaults_are_detached_from_declaration_and_caller() -> None:
    """Missing optional object defaults are detached on every normalization."""
    shared: dict[str, Any] = {"tags": ["original"]}
    defn = _definition(
        inputs=[
            FieldDef(
                key="settings",
                type=FieldType.object,
                required=False,
                default=shared,
                fields=[FieldDef(key="tags", type=FieldType.list)],
            )
        ]
    )
    assert validate_inputs(defn, {}) == []
    first = _normalize_task_inputs(defn, {})
    first["settings"]["tags"].append("changed")
    assert _normalize_task_inputs(defn, {}) == {"settings": {"tags": ["original"]}}
    assert shared == {"tags": ["original"]}


@pytest.mark.parametrize("value", [True, "1", 1.2])
def test_int_rejects_non_integer_values(value: Any) -> None:
    """Integer input excludes bool, text, and fractional numbers."""
    defn = _definition(inputs=[FieldDef(key="count", type=FieldType.int)])
    assert [error.field for error in validate_inputs(defn, {"count": value})] == ["count"]


def test_float_accepts_int_but_rejects_bool() -> None:
    """Float input permits int, but does not treat bool as numeric."""
    defn = _definition(inputs=[FieldDef(key="ratio", type=FieldType.float)])
    assert validate_inputs(defn, {"ratio": 1}) == []
    assert [error.field for error in validate_inputs(defn, {"ratio": True})] == ["ratio"]


def test_input_errors_are_sorted_and_recursive_without_mutation() -> None:
    """Every input violation has a stable dotted path without payload edits."""
    defn = _definition(
        inputs=[
            FieldDef(key="zeta", type=FieldType.list),
            FieldDef(
                key="profile",
                type=FieldType.object,
                fields=[FieldDef(key="name"), FieldDef(key="age", type=FieldType.int)],
            ),
        ]
    )
    payload = {"zeta": {}, "profile": {"age": True, "extra": 4}, "alpha": 1}
    original = deepcopy(payload)

    errors = validate_inputs(defn, payload)

    assert [error.field for error in errors] == ["alpha", "profile.age", "profile.extra", "profile.name", "zeta"]
    assert all(error.code == "FIELD_INVALID" for error in errors)
    assert payload == original


def test_output_errors_are_sorted_and_recursive_without_mutation() -> None:
    """Output validation applies the same nested typing and key checks."""
    defn = _definition(
        outputs=[
            FieldDef(key="status", type=FieldType.str),
            FieldDef(
                key="data",
                type=FieldType.object,
                fields=[FieldDef(key="items", type=FieldType.list), FieldDef(key="count", type=FieldType.float)],
            ),
        ]
    )
    output = {"status": 3, "data": {"items": {}, "count": False, "spare": 1}, "extra": None}
    original = deepcopy(output)

    errors = validate_outputs(defn, output)

    assert [error.field for error in errors] == ["data.count", "data.items", "data.spare", "extra", "status"]
    assert output == original


def test_json_is_black_box_and_untyped_object_still_requires_mapping() -> None:
    """JSON accepts any value while object retains its container constraint."""
    defn = _definition(inputs=[FieldDef(key="blob", type=FieldType.json), FieldDef(key="obj", type=FieldType.object)])
    assert validate_inputs(defn, {"blob": object(), "obj": {"anything": True}}) == []
    assert [error.field for error in validate_inputs(defn, {"blob": None, "obj": []})] == ["obj"]


def test_missing_optional_output_is_accepted_even_with_default() -> None:
    """Optional output defaults are not materialized or validated at runtime."""
    defn = _definition(
        outputs=[
            FieldDef(
                key="result",
                type=FieldType.object,
                fields=[FieldDef(key="optional", type=FieldType.int, required=False, default="bad_default")],
            )
        ]
    )
    assert validate_outputs(defn, {"result": {}}) == []


def test_shared_field_values_do_not_fill_or_mutate_optional_output_defaults() -> None:
    """The common node/flow/structured gate leaves genuinely absent outputs absent."""
    fields = [
        FieldDef(key="value", type="object", fields=[FieldDef(key="count", type="int", required=False, default=7)])
    ]
    values = {"value": {}}
    assert validate_field_values(fields, values, prefix="result.") == []
    assert values == {"value": {}}
    assert [error.field for error in validate_field_values(fields, {"value": {"count": True}}, prefix="result.")] == [
        "result.value.count"
    ]
