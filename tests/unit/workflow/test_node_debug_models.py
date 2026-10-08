"""HTTP DTO boundary behavior, including absent versus explicit null."""

import json
from typing import Any

from pydantic import TypeAdapter, ValidationError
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


@pytest.mark.parametrize("mode", ["python", "json"])
def test_indexed_requirement_filter_preserves_original_default_presence(mode: str) -> None:
    """Filtering a list must retain each surviving FieldDef's own default presence."""
    requirement = schema.DebugRequirement(
        path=["input", "payload"], binding_path=None, type="object",
        fields=[
            FieldDef(key="first", type="json"),
            FieldDef(key="second", type="json", default=None),
            FieldDef(key="third", type="object", fields=[
                FieldDef(key="nested_absent", type="json"),
                FieldDef(key="nested_null", type="json", default=None),
            ]),
        ],
        required=True, source="binding", uses=[], has_default=False, default=None,
    )
    cases = [
        ({"fields": {0}}, None, "first", False),
        ({"fields": {-1: {"fields": {-1}}}}, None, "third", True),
        ({"fields": {"__all__": {"key", "default"}}}, None, "first", False),
        (None, {"fields": {0, 2}}, "second", True),
    ]
    for include, exclude, key, has_default in cases:
        dumped = requirement.model_dump(mode=mode, include=include, exclude=exclude)
        field = dumped["fields"][0]
        if "key" in field:
            assert field["key"] == key
        if key == "third":
            nested = field["fields"][0]
            assert nested["key"] == "nested_null"
            assert nested["default"] is None
        else:
            assert ("default" in field) is has_default


@pytest.mark.parametrize("mode", ["python", "json"])
def test_mixed_all_and_indexed_filters_preserve_nested_correspondence(mode: str) -> None:
    """Standard Pydantic selector unions retain each selected declaration's presence."""
    fields = [
        FieldDef(key="first", type="json"),
        FieldDef(key="second", type="json", default=None),
        FieldDef(key="third", type="object", fields=[
            FieldDef(key="nested_absent", type="json"),
            FieldDef(key="nested_null", type="json", default=None),
        ]),
    ]
    requirement = schema.DebugRequirement(
        path=["input", "payload"], binding_path=None, type="object", fields=fields,
        required=True, source="binding", uses=[], has_default=False, default=None,
    )
    selectors = [
        ({"fields": {"__all__": {"key", "default"}, -1: {"fields": {-1: {"key", "default"}}}}}, None),
        ({"fields": {"__all__": {"key"}, 1: {"default"}}}, None),
        ({"fields": {"__all__": {"key", "default"}, 1: True}}, None),
        ({"fields": {"__all__": {"key", "fields"}, -1: {"fields": {-1: {"default"}}}}}, None),
        (None, {"fields": {"__all__": {"description"}, -1: {"fields": {0}}}}),
    ]
    by_key = {field.key: field for field in fields}
    for include, exclude in selectors:
        actual = requirement.model_dump(mode=mode, include=include, exclude=exclude)["fields"]
        standard = TypeAdapter(list[FieldDef]).dump_python(
            fields, mode=mode,
            include=include["fields"] if include else None,
            exclude=exclude["fields"] if exclude else None,
        )
        assert [field["key"] for field in actual] == [field["key"] for field in standard]
        for selected, pydantic_selected in zip(actual, standard, strict=True):
            original = by_key[selected["key"]]
            assert ("default" in selected) is ("default" in pydantic_selected and "default" in original.model_fields_set)
            if selected["key"] == "third" and isinstance(selected.get("fields"), list):
                nested = selected["fields"]
                original_nested = {field.key: field for field in original.fields or []}
                for child in nested:
                    if "key" in child:
                        assert ("default" in child) is ("default" in original_nested[child["key"]].model_fields_set)
                    else:
                        assert child == {"default": None}


@pytest.mark.parametrize("mode", ["python", "json"])
def test_all_nested_field_with_indexed_child_keeps_standard_correspondence(mode: str) -> None:
    """A full __all__ nested include still owns children under a narrower index rule."""
    requirement = schema.DebugRequirement(
        path=["input", "payload"], binding_path=None, type="object",
        fields=[FieldDef(key="outer", type="object", fields=[
            FieldDef(key="absent", type="json"), FieldDef(key="declared_null", type="json", default=None),
        ])],
        required=True, source="binding", uses=[], has_default=False, default=None,
    )
    include = {"fields": {"__all__": {"fields"}, 0: {"fields": {0: {"key", "default"}}}}}
    standard = TypeAdapter(list[FieldDef]).dump_python(requirement.fields, mode=mode, include=include["fields"])
    actual = requirement.model_dump(mode=mode, include=include)["fields"]
    assert len(actual) == len(standard) == 1
    selected = actual[0]["fields"]
    assert len(selected) == len(standard[0]["fields"])
    assert selected == [{"key": "absent"}]
    include_last = {"fields": {"__all__": {"fields"}, 0: {"fields": {-1: {"key", "default"}}}}}
    standard_last = TypeAdapter(list[FieldDef]).dump_python(
        requirement.fields, mode=mode, include=include_last["fields"]
    )
    selected_last = requirement.model_dump(mode=mode, include=include_last)["fields"][0]["fields"]
    assert len(selected_last) == len(standard_last[0]["fields"]) == 1
    assert selected_last == [{"key": "declared_null", "default": None}]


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
