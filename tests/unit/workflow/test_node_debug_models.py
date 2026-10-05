"""HTTP DTO boundary behavior, including absent versus explicit null."""

import json
from typing import Any

from pydantic import ValidationError
import pytest

from app.schemas import workflow_debug as schema
from app.workflow import validation
from app.workflow.dsl import FieldDef
from tests.unit.workflow.p6_debug_fixtures import debug_definition, debug_nested_json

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


@pytest.mark.parametrize("explicit_null", [False, True])
def test_debug_definition_roundtrip_preserves_default_presence(explicit_null: bool) -> None:
    """Debug JSON keeps absent defaults distinct from declared JSON null."""
    field = FieldDef(key="payload", type="json", **({"default": None} if explicit_null else {}))
    definition = debug_definition({"ref": ["input", "payload"]}, fields=[field])
    request = schema.DebugPrepareRequest(definition=definition)
    request = schema.DebugPrepareRequest.model_validate_json(request.model_dump_json())
    target, report = validation._analyze_debug_target(
        request.definition, node_key="emit", ctx=validation.ValidationContext(), allow_pin=True
    )
    assert report.ok and target is not None
    assert target.requirements[0].has_default is explicit_null
    requirement = schema.DebugRequirement(
        **vars(target.requirements[0])
        | {
            "path": ["input", "payload"],
            "binding_path": ["input", "payload"],
            "uses": [list(use) for use in target.requirements[0].uses],
        }
    )
    response = schema.DebugPrepareResponse(
        definition=target.definition,
        definition_hash="a" * 64,
        base_version=1,
        node_key="emit",
        node_type="python",
        requirements=[requirement],
        loop_context=None,
        warnings=[],
        limits=schema.DebugLimits(
            timeout_seconds=1, request_bytes=1, process_nodes=1, process_bytes=1, result_bytes=1
        ),
    )
    wire = json.loads(response.model_dump_json())
    assert ("default" in wire["definition"]["inputs"][0]) is explicit_null
    execute = schema.DebugExecuteRequest.model_validate(
        {"definition": wire["definition"], "definition_hash": wire["definition_hash"]}
    )
    again, report = validation._analyze_debug_target(
        execute.definition, node_key="emit", ctx=validation.ValidationContext(), allow_pin=False
    )
    assert report.ok and again is not None
    assert again.requirements[0].has_default is explicit_null
    # Frozen canonical serialization remains untouched, including its null default.
    assert execute.definition.model_dump(mode="json")["inputs"][0]["default"] is None


def test_requirement_fields_keep_nested_default_presence() -> None:
    """Object requirement fields survive UI JSON without inventing child defaults."""
    requirement = schema.DebugRequirement(
        path=["input", "payload"],
        binding_path=["input", "payload"],
        type="object",
        fields=[
            FieldDef(
                key="a",
                type="object",
                fields=[FieldDef(key="b", type="json"), FieldDef(key="c", type="json", default=None)],
            )
        ],
        required=True,
        source="binding",
        uses=[["definition", "nodes", "0", "inputs", "value"]],
        has_default=False,
        default=None,
    )
    restored = schema.DebugRequirement.model_validate_json(requirement.model_dump_json())
    assert restored.fields is not None and restored.fields[0].fields is not None
    absent, explicit = restored.fields[0].fields
    assert "default" not in absent.model_fields_set
    assert "default" in explicit.model_fields_set


def test_request_rejects_unserializable_deep_default_with_safe_location() -> None:
    """A draft that cannot be returned/hash-serialized fails at the request boundary."""
    definition = debug_definition().model_dump(mode="json")
    definition["inputs"] = [{"key": "payload", "type": "json", "required": False, "default": debug_nested_json(600)}]
    with pytest.raises(ValidationError) as caught:
        schema.DebugPrepareRequest.model_validate({"definition": definition})
    errors = caught.value.errors(include_input=False, include_context=False)
    assert errors[0]["loc"][:1] == ("definition",)
    assert "leaf" not in errors[0]["msg"]


def test_debug_wire_serialization_retains_named_openapi_contracts() -> None:
    """Presence-preserving JSON serialization must not turn typed responses into free dictionaries."""
    output_schema = schema.DebugPrepareResponse.model_json_schema(mode="serialization")
    assert output_schema["additionalProperties"] is False
    assert output_schema["properties"]["node_key"]["type"] == "string"
    assert output_schema["$defs"]["WorkflowDefinition"]["properties"]["nodes"]["type"] == "array"
    assert output_schema["$defs"]["DebugRequirement"]["properties"]["has_default"]["type"] == "boolean"
