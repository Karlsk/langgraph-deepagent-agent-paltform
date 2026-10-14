"""Descriptor consistency, registry isolation and pure cold imports (zero I/O)."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from app.workflow.dsl import FieldDef, FieldType, Node, Edge, WorkflowDefinition
from app.workflow.node_descriptors import InputSlot, NodeDescriptor, NodeStaticIssue
from app.workflow.node_types import get_node_descriptor, list_node_descriptors
from app.workflow.nodes import factory
from app.workflow.nodes.http_node import HTTPConfig, DEFAULT_OUTPUTS as HTTP_OUTPUTS
from app.workflow.nodes.llm_node import LLMConfig, DEFAULT_OUTPUTS as LLM_OUTPUTS
from app.workflow.nodes.loop_node import LoopConfig, DEFAULT_OUTPUTS as LOOP_OUTPUTS
from app.workflow.nodes.python_node import PythonConfig
from app.workflow.nodes.react_node import ReactConfig, DEFAULT_OUTPUTS as REACT_OUTPUTS
from app.workflow.rules import SubWorkflowNodeConfig
from tests.unit.workflow.nodes.test_factory import RecordingNode

from app.workflow.catalog import build_catalog
from app.workflow.validation import Phase, ValidationContext, validate_definition

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "kind,model,outputs,mode",
    [
        ("llm", LLMConfig, LLM_OUTPUTS, "fixed"),
        ("react", ReactConfig, REACT_OUTPUTS, "fixed"),
        ("http", HTTPConfig, HTTP_OUTPUTS, "response-schema"),
        ("python", PythonConfig, [], "declared"),
        ("loop", LoopConfig, LOOP_OUTPUTS, "fixed"),
        ("subworkflow", SubWorkflowNodeConfig, [], "dependency"),
    ],
)
def test_descriptor_matches_original_model_and_outputs(
    kind: str, model: Any, outputs: list[FieldDef], mode: str
) -> None:
    """Descriptor matches original model and outputs."""
    descriptor = get_node_descriptor(kind)
    assert descriptor is not None
    assert descriptor.config_schema == model.model_json_schema()
    assert descriptor.default_outputs == outputs
    assert descriptor.output_mode == mode
    assert descriptor.revision
    for key, field in model.model_fields.items():
        if field.is_required() or (kind in {"llm", "react"} and key in {"temperature", "max_tokens", "top_p"}):
            assert key not in descriptor.defaults
        else:
            assert descriptor.defaults[field.alias or key] == field.get_default(call_default_factory=True)


def test_collection_is_sorted_stable_and_deeply_isolated() -> None:
    """Collection is sorted stable and deeply isolated."""
    first = list_node_descriptors()
    assert {item.type for item in first.node_types} >= {"llm", "react", "http", "python", "subworkflow", "loop"}
    assert [item.type for item in first.node_types] == sorted(item.type for item in first.node_types)
    llm = next(item for item in first.node_types if item.type == "llm")
    llm.defaults["extra_params"]["secret-test"] = "must-not-leak"
    llm.default_outputs[2].fields[0].key = "corrupted"
    second = list_node_descriptors()
    assert second.revision == first.revision
    assert "secret-test" not in second.model_dump_json()
    assert get_node_descriptor("llm").default_outputs[2].fields[0].key == "in"


def test_legacy_and_explicit_plugin_registration_are_atomic() -> None:
    """Legacy and explicit plugin registration are atomic."""
    factory.register_node_type("plugin", RecordingNode)
    descriptor = get_node_descriptor("plugin")
    assert descriptor is not None and descriptor.inputs_open
    assert descriptor.defaults == {} and descriptor.default_outputs == []
    explicit = NodeDescriptor(
        type="plugin",
        input_slots={"x": InputSlot(accepted_types=[FieldType.str])},
        inputs_open=False,
        default_outputs=[FieldDef(key="result")],
    )
    factory.register_node_type("plugin", RecordingNode, descriptor=explicit)
    explicit.default_outputs[0].key = "corrupted"
    assert get_node_descriptor("plugin").default_outputs[0].key == "result"
    assert isinstance(factory.create_node(Node(key="p", type="plugin")), RecordingNode)
    before = list_node_descriptors().revision
    with pytest.raises(ValueError):
        factory.register_node_type("plugin", RecordingNode, descriptor=NodeDescriptor(type="other"))
    assert list_node_descriptors().revision == before
    assert get_node_descriptor("plugin").type == "plugin"


def test_cold_pure_imports_do_not_load_runtime_or_host() -> None:
    """Cold pure imports do not load runtime or host."""
    script = """import sys, json
from app.workflow.node_types import list_node_descriptors
value = list_node_descriptors().model_dump(mode="json")
assert len(value["node_types"]) == 7
assert not any(name.startswith(("app.core", "app.services", "app.workflow.nodes", "langchain", "langgraph", "httpx")) for name in sys.modules)
print(json.dumps(value, sort_keys=True))
"""
    result = subprocess.run(  # noqa: S603 — fixed interpreter and authored cold-import program
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "OPENAI_API_KEY": "spec01-never-export-key"},
    )
    assert result.returncode == 0, result.stderr
    assert len(json.loads(result.stdout)["node_types"]) == 7
    assert "spec01-never-export-key" not in result.stdout


def test_plugin_descriptor_checker_and_catalog_share_registered_semantics() -> None:
    """One plugin registration supplies defaults, input type checks and field issues."""
    descriptor = NodeDescriptor(
        type="semantic_plugin",
        inputs_open=False,
        input_slots={"text": InputSlot(accepted_types=[FieldType.str], required=True)},
        default_outputs=[FieldDef(key="result", type=FieldType.str)],
    )

    def static_check(node: Node) -> list[NodeStaticIssue]:
        return (
            [NodeStaticIssue(code="NODE_CONFIG_INVALID", path=("config", "setting"), message="setting required")]
            if not node.config.get("setting")
            else []
        )

    factory.register_node_type("semantic_plugin", RecordingNode, descriptor=descriptor, static_check=static_check)
    root = Node(
        key="root",
        type="semantic_plugin",
        config={"setting": True},
        inputs={"text": "literal"},
        outputs=[FieldDef(key="number", type=FieldType.int)],
    )
    consumer = Node(
        key="use", type="semantic_plugin", inputs={"text": {"ref": ["nodes", "root", "outputs", "number"]}}
    )
    definition = WorkflowDefinition(
        workflow_id="plugin_semantics",
        entry_point="root",
        nodes=[root, consumer],
        edges=[Edge(source="root", target="use")],
    )
    issues = validate_definition(definition, ValidationContext(phase=Phase.publish)).issues
    assert any(item.code == "REF_TYPE_INCOMPATIBLE" for item in issues)
    assert any(
        item.code == "NODE_CONFIG_INVALID"
        and item.path == ("nodes", "1", "config", "setting")
        and item.phase is Phase.publish
        for item in issues
    )
    assert build_catalog(definition).nodes["use"].outputs[0].path == ["nodes", "use", "outputs", "result"]
    # The original plugin snapshot path retains open input semantics and no new checker.
    historical = validate_definition(definition, ValidationContext(node_admission="snapshot"))
    assert not any(item.code in {"NODE_CONFIG_INVALID", "REF_TYPE_INCOMPATIBLE"} for item in historical.issues)
    definition.nodes[1].inputs["unknown"] = "kept"
    assert any(
        item.code == "NODE_INPUTS_UNKNOWN_KEY" for item in validate_definition(definition, ValidationContext()).issues
    )


def test_frontend_server_fixture_cannot_drift_from_builtin_descriptors() -> None:
    """Frontend test defaults are generated server facts, not a second semantic table."""
    fixture = json.loads((Path(__file__).parents[3] / "agent-web/tests/fixtures/node-descriptors.json").read_text())
    assert {item["type"] for item in fixture["node_types"]} == {
        "llm",
        "react",
        "http",
        "python",
        "loop",
        "subworkflow",
        "output",
    }
    for item in fixture["node_types"]:
        descriptor = get_node_descriptor(item["type"])
        assert descriptor is not None
        assert descriptor.model_dump(mode="json") == item
