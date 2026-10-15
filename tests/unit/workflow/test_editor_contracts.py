"""Closed editor contracts and lossless HTTP declarations (Spec 03 F01)."""

from importlib import import_module
from importlib.util import find_spec
from typing import Any

import pytest
from pydantic import ValidationError

pytestmark = pytest.mark.unit


@pytest.fixture
def contracts() -> Any:
    """Load the newly introduced pure contract at the public boundary."""
    assert find_spec("app.workflow.editor_contracts") is not None, "editor contracts are not implemented"
    return import_module("app.workflow.editor_contracts")


@pytest.fixture
def wire() -> Any:
    """Load HTTP projections independently of a live server."""
    assert find_spec("app.schemas.workflow_editor") is not None, "editor HTTP contracts are not implemented"
    return import_module("app.schemas.workflow_editor")


def test_consumer_contract_is_closed_and_mode_is_explicit(contracts: Any) -> None:
    """Invalid positions and implicit modes must never enter candidate requests."""
    valid = {
        "node_key": "writer",
        "field_path": ["nodes", "0", "inputs", "user_prompt"],
        "phase": "input",
        "binding_mode": "ref",
    }
    assert contracts.VariableConsumer.model_validate(valid).binding_mode == "ref"
    assert contracts.VariableConsumer.model_validate({**valid, "binding_mode": "template"}).binding_mode == "template"
    for patch in (
        {"phase": "after_node"},
        {"field_path": []},
        {"field_path": ["nodes", ""]},
        {"binding_mode": "auto"},
        {"extra": True},
        {"node_key": ""},
    ):
        with pytest.raises(ValidationError):
            contracts.VariableConsumer.model_validate({**valid, **patch})
    with pytest.raises(ValidationError):
        contracts.VariableConsumer.model_validate(
            {key: value for key, value in valid.items() if key != "binding_mode"}
        )


def test_state_candidates_are_typed_and_unavailable_reasons_survive(contracts: Any) -> None:
    """State is selectable; credential samples and invented field types are rejected."""
    candidate = {
        "path": ["state", "count"],
        "label": "count",
        "source": "state",
        "type": "int",
        "available": False,
        "reason": "REF_TYPE_INCOMPATIBLE",
        "declaration_path": ["state", "count"],
    }
    parsed = contracts.VariableCandidate.model_validate(candidate)
    assert parsed.model_dump(mode="json") == candidate
    for patch in ({"source": "secrets"}, {"type": "nullable"}, {"sample": "sensitive"}):
        with pytest.raises(ValidationError):
            contracts.VariableCandidate.model_validate({**candidate, **patch})
    with pytest.raises(ValidationError):
        contracts.VariableCandidates.model_validate({"revision": "r", "entries": [candidate], "extra": 1})


def test_preview_preserves_omitted_null_zero_and_false_and_omits_only_candidates(wire: Any) -> None:
    """Wire omission must not erase explicit nulls or synthesize field defaults."""
    definition = {
        "workflow_id": "editor_contract",
        "entry_point": "writer",
        "nodes": [{"key": "writer", "type": "llm"}],
        "inputs": [
            {"key": "missing", "required": False},
            {"key": "explicit", "default": None},
            {"key": "count", "type": "int", "default": 0},
            {"key": "flag", "type": "bool", "default": False},
        ],
        "config": {"null": None},
    }
    request = wire.WorkflowPreviewRequest.model_validate({"definition": definition})
    preview = wire.WorkflowValidationPreview(
        definition=request.definition,
        catalog={"sys": [], "input": [], "config": [], "state": [], "nodes": {}},
        warnings=[],
    )
    serialized = preview.model_dump(mode="json")
    assert "candidates" not in serialized
    fields = serialized["definition"]["inputs"]
    assert "default" not in fields[0]
    assert fields[1]["default"] is None
    assert fields[2]["default"] == 0
    assert fields[3]["default"] is False
    assert serialized["definition"]["config"] == {"null": None}
    with pytest.raises(ValidationError):
        wire.WorkflowPreviewRequest.model_validate(definition)
    with pytest.raises(ValidationError):
        wire.WorkflowPreviewRequest.model_validate({"definition": definition, "accepted_types": ["str"]})


def test_version_contract_is_a_closed_positive_exact_snapshot_projection(wire: Any) -> None:
    """Snapshot queries expose only a positive pinned I/O projection."""
    data = {
        "workflow_id": "child",
        "version": 2,
        "schema_version": "2",
        "kind": "task",
        "status": "published",
        "body_hash": "a" * 64,
        "inputs": [{"key": "argument", "required": False}],
        "outputs": [],
        "descriptor_revision": "b" * 64,
    }
    parsed = wire.WorkflowVersionContract.model_validate(data)
    assert parsed.version == 2
    assert "default" not in parsed.model_dump(mode="json")["inputs"][0]
    for patch in ({"version": 0}, {"version": -1}, {"version": 1.2}, {"definition": {}}, {"schema_version": "3"}):
        with pytest.raises(ValidationError):
            wire.WorkflowVersionContract.model_validate({**data, **patch})


def test_preview_keeps_existing_pin_warning_shape(wire: Any) -> None:
    """A candidate extension must not replace existing pin-warning metadata."""
    warning = {
        "code": "SUBWORKFLOW_VERSION_PINNED",
        "workflow_id": "parent",
        "node_key": "call",
        "referenced_id": "child",
        "version": 2,
        "field": "nodes/0/config/version",
    }
    preview = wire.WorkflowValidationPreview(
        definition={"workflow_id": "parent", "entry_point": "call", "nodes": [{"key": "call", "type": "subworkflow"}]},
        catalog={"sys": [], "input": [], "config": [], "state": [], "nodes": {}},
        warnings=[warning],
    )
    assert preview.model_dump(mode="json")["warnings"] == [warning]


def test_wire_serialization_schema_still_describes_typed_contract(wire: Any) -> None:
    """Presence-preserving serializers must not erase public DTO fields from JSON Schema."""
    schema = wire.WorkflowVersionContract.model_json_schema(mode="serialization")
    assert schema["properties"]["version"]["exclusiveMinimum"] == 0
    assert schema["properties"]["kind"]["enum"] == ["task", "chat"]
    assert "definition" in wire.WorkflowPreviewRequest.model_json_schema(mode="serialization")["properties"]
