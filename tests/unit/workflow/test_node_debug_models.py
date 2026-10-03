"""HTTP DTO boundary behavior, including absent versus explicit null."""

from typing import Any

from pydantic import ValidationError
import pytest

from app.schemas import workflow_debug as schema
from tests.unit.workflow.p6_debug_fixtures import debug_definition

pytestmark = pytest.mark.unit


def test_binding_missing_is_not_null() -> None:
    """Binding missing is not null."""
    with pytest.raises(ValidationError):
        schema.DebugBinding.model_validate({"path": ["input", "payload"]})
    assert schema.DebugBinding.model_validate({"path": ["input", "payload"], "value": None}).value is None


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {1: "bad"}, (1, 2), object()])
def test_bindings_require_finite_literal_json(value: Any) -> None:
    """Bindings require finite literal json."""
    with pytest.raises(ValidationError):
        schema.DebugBinding(path=["input", "payload"], value=value)


@pytest.mark.parametrize(
    "payload",
    [
        {"iteration_index": True},
        {"iteration_index": -1},
        {"iteration_index": "1"},
        {"run_id": "forged"},
        {"history": [{"role": "system", "content": "x"}]},
        {"history": [{"role": "user", "content": 1}]},
    ],
)
def test_context_rejects_invalid_or_extra_fields(payload: dict[str, Any]) -> None:
    """Context rejects invalid or extra fields."""
    with pytest.raises(ValidationError):
        schema.DebugContext.model_validate(payload)


def test_request_definition_retains_existing_top_level_tolerance() -> None:
    """Request definition retains existing top level tolerance."""
    definition = debug_definition().model_dump()
    definition["comment"] = "annotation"
    request = schema.DebugPrepareRequest(definition=definition)
    assert request.definition.workflow_id == "debug_sample"
    with pytest.raises(ValidationError):
        schema.DebugPrepareRequest(definition=definition, surprise=True)


def test_execute_defaults_and_context_presence_survive_roundtrip() -> None:
    """Execute defaults and context presence survive roundtrip."""
    request = schema.DebugExecuteRequest(definition=debug_definition(), definition_hash="a" * 64)
    assert request.bindings == []
    assert request.context.model_dump(exclude_unset=True) == {}
    context = schema.DebugContext(iteration_item=None)
    assert context.model_dump(exclude_unset=True) == {"iteration_item": None}


def test_limits_and_hash_are_validated() -> None:
    """Limits and hash are validated."""
    with pytest.raises(ValidationError):
        schema.DebugLimits(timeout_seconds=True, request_bytes=1, process_nodes=1, process_bytes=1, result_bytes=1)
    with pytest.raises(ValidationError):
        schema.DebugExecuteRequest(definition=debug_definition(), definition_hash="bad")
