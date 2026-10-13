"""Unit tests for app/workflow/dsl.py (spec-p1 TC-P1-01a).

Covers the DSL data model layer: FieldDef constraints, SecretRef shape,
ConditionTree unary-op rule, Node/WorkflowDefinition invariants, and
load_dsl_from_yaml. Zero network / zero LLM / zero external services.
"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.workflow.dsl import (
    ConditionOp,
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    MemoryConfig,
    Node,
    SecretRef,
    StateVar,
    WorkflowDefinition,
    load_dsl_from_yaml,
)

pytestmark = pytest.mark.unit


def _minimal_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="demo",
        entry_point="greet",
        nodes=[Node(key="greet", type="llm")],
        outputs=[FieldDef(key="response", type=FieldType.str)],
    )


class TestFieldDef:
    def test_minimal_defaults(self) -> None:
        field = FieldDef(key="input")
        assert field.type is FieldType.str
        assert field.required is True
        assert field.default is None
        assert field.description == ""
        assert field.fields is None

    @pytest.mark.parametrize(
        "bad_key",
        ["Bad-Key", "1abc", "", "has space", "中文", "_x", "a-b", "3b241101-e2bb-4255-8caf-4136c566a962"],
    )
    def test_invalid_key_raises(self, bad_key: str) -> None:
        with pytest.raises(ValidationError):
            FieldDef(key=bad_key)

    @pytest.mark.parametrize("good_key", ["a", "input", "a1_b2", "device_id"])
    def test_valid_keys(self, good_key: str) -> None:
        assert FieldDef(key=good_key).key == good_key

    def test_invalid_type_raises(self) -> None:
        with pytest.raises(ValidationError):
            FieldDef(key="input", type="text")  # type: ignore[arg-type]

    def test_fields_forbidden_on_str(self) -> None:
        with pytest.raises(ValidationError):
            FieldDef(key="input", type=FieldType.str, fields=[FieldDef(key="sub")])

    def test_fields_forbidden_on_json(self) -> None:
        with pytest.raises(ValidationError):
            FieldDef(key="input", type=FieldType.json, fields=[FieldDef(key="sub")])

    def test_fields_allowed_on_object(self) -> None:
        field = FieldDef(
            key="input",
            type=FieldType.object,
            fields=[FieldDef(key="sub", type=FieldType.str)],
        )
        assert field.fields is not None
        assert field.fields[0].key == "sub"

    def test_extra_key_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            FieldDef(key="input", unknown="x")  # type: ignore[call-arg]


class TestSecretRef:
    def test_env_only(self) -> None:
        assert SecretRef(env="SDN_PASSWORD").env == "SDN_PASSWORD"

    def test_provider_only(self) -> None:
        assert SecretRef(provider="vault://x").provider == "vault://x"

    def test_both_set_raises(self) -> None:
        with pytest.raises(ValidationError):
            SecretRef(env="A", provider="B")

    def test_neither_set_raises(self) -> None:
        with pytest.raises(ValidationError):
            SecretRef()

    def test_plaintext_value_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            SecretRef(value="abc")  # type: ignore[call-arg]


class TestConditionTree:
    def test_binary_op_with_right(self) -> None:
        tree = ConditionTree(op=ConditionOp.eq, left="x", right="OK")
        assert tree.op is ConditionOp.eq

    def test_unary_op_forbids_right(self) -> None:
        with pytest.raises(ValidationError):
            ConditionTree(op=ConditionOp.is_empty, left="x", right="y")

    def test_unary_op_without_right(self) -> None:
        tree = ConditionTree(op=ConditionOp.truthy, left="x")
        assert tree.right is None


class TestStateVar:
    def test_defaults(self) -> None:
        var = StateVar()
        assert var.type is FieldType.str
        assert var.reducer == "last"

    def test_add_reducer(self) -> None:
        assert StateVar(type=FieldType.list, default=[], reducer="add").reducer == "add"


class TestMemoryConfig:
    def test_defaults(self) -> None:
        config = MemoryConfig()
        assert config.enabled is False
        assert config.strategy == "full"
        assert config.window is None


class TestNode:
    def test_minimal_defaults(self) -> None:
        node = Node(key="greet", type="llm")
        assert node.name == ""
        assert node.inputs == {}
        assert node.config == {}
        assert node.outputs == []
        assert node.is_answer is False

    def test_extra_key_forbidden(self) -> None:
        with pytest.raises(ValidationError):
            Node(key="greet", type="llm", sub_type="x")  # type: ignore[call-arg]


class TestEdge:
    def test_minimal(self) -> None:
        edge = Edge(source="a", target="END")
        assert edge.condition is None
        assert edge.label is None


class TestWorkflowDefinition:
    def test_minimal_definition(self) -> None:
        defn = _minimal_definition()
        assert defn.schema_version == "2"
        assert defn.kind == "task"
        assert defn.status == "draft"
        assert defn.version == 1
        assert defn.max_cycles == 25

    def test_duplicate_node_keys_raise(self) -> None:
        with pytest.raises(ValidationError):
            WorkflowDefinition(
                workflow_id="demo",
                entry_point="a",
                nodes=[Node(key="a", type="llm"), Node(key="a", type="http")],
                outputs=[FieldDef(key="response")],
            )

    def test_empty_nodes_raise(self) -> None:
        with pytest.raises(ValidationError):
            WorkflowDefinition(
                workflow_id="demo",
                entry_point="a",
                nodes=[],
                outputs=[FieldDef(key="response")],
            )

    def test_top_level_extra_ignored(self) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            outputs=[FieldDef(key="response")],
            comment_key="annotation",
        )
        assert defn.workflow_id == "demo"


class TestLoadDslFromYaml:
    def _write(self, tmp_path: Path, content: str) -> Path:
        path = tmp_path / "wf.yaml"
        path.write_text(content, encoding="utf-8")
        return path

    def test_loads_valid_file(self, tmp_path: Path) -> None:
        path = self._write(
            tmp_path,
            """
schema_version: "2"
workflow_id: demo
kind: task
entry_point: greet
outputs:
  - key: response
    type: str
nodes:
  - key: greet
    type: llm
""",
        )
        defn = load_dsl_from_yaml(path)
        assert defn.workflow_id == "demo"
        assert defn.nodes[0].key == "greet"

    def test_wrong_schema_version_raises(self, tmp_path: Path) -> None:
        path = self._write(
            tmp_path,
            """
workflow_id: demo
entry_point: greet
nodes:
  - name: greet
    type: llm
""",
        )
        with pytest.raises(ValueError, match="schema_version"):
            load_dsl_from_yaml(path)

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            load_dsl_from_yaml(tmp_path / "nope.yaml")

    def test_invalid_yaml_raises(self, tmp_path: Path) -> None:
        path = tmp_path / "bad.yaml"
        path.write_text("a: [unclosed", encoding="utf-8")
        with pytest.raises(ValueError):
            load_dsl_from_yaml(path)

    def test_non_mapping_raises(self, tmp_path: Path) -> None:
        path = self._write(tmp_path, "- 1\n- 2\n")
        with pytest.raises(ValueError):
            load_dsl_from_yaml(path)
