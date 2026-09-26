"""Unit tests for app.workflow.nodes.factory v2 (spec-p2, CONTRACT §4.8 / R4).

v2 shape: one registry lookup, no built-in branches and no signature probing.
Every node class — built-in or plugin — takes the uniform constructor
``(key, config, inputs, outputs=None, deps=None)``, and capabilities reach nodes
inside ``NodeDeps`` (§4.12) rather than as factory parameters, so adding a node
type never touches this module.

Zero network / zero LLM: nodes are constructed, never executed.
"""

from __future__ import annotations

from typing import Any, override

import pytest

from app.workflow.dsl import FieldDef, FieldType, Node
from app.workflow.nodes import factory
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import create_node, list_node_types, register_node_type
from app.workflow.nodes.http_node import HTTPNode
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.nodes.python_node import PythonNode
from app.workflow.nodes.react_node import ReactNode
from app.workflow.nodes.subworkflow_node import SubWorkflowNode
from app.workflow.ports import NodeDeps
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


class RecordingNode(BaseNode):
    """Plugin double with the uniform v2 constructor; records what it was handed."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Store the constructor arguments for assertions."""
        super().__init__(key, "recording", config, outputs, deps)
        self.seen_inputs = {} if inputs is None else inputs
        self.seen_outputs = outputs
        self.seen_deps = deps

    @override
    def validate_config(self) -> None:
        """Nothing to validate for the double."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Never called in this suite."""
        return {}


class FeatureAwareNode(RecordingNode):
    """Plugin double that declares one workflow-level ctor knob."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
        *,
        allow_private_networks: bool = True,
    ) -> None:
        """Record the threaded workflow-level switch."""
        super().__init__(key, config, inputs, outputs, deps)
        self.allow_private_networks = allow_private_networks


def make_definition(node_type: str, **kwargs: Any) -> Node:
    """A minimal DSL node of the given type."""
    return Node.model_validate({"key": kwargs.pop("key", "n1"), "type": node_type, **kwargs})


class TestRegistry:
    def test_register_and_list(self) -> None:
        """A registered plugin type becomes discoverable."""
        register_node_type("recording", RecordingNode)
        assert "recording" in list_node_types()

    def test_register_rejects_non_basenode_subclass(self) -> None:
        """register_node_type raises TypeError for a non-BaseNode class (R4)."""

        class NotANode:
            pass

        with pytest.raises(TypeError, match="BaseNode subclass"):
            register_node_type("bad", NotANode)  # pyright: ignore[reportArgumentType]

    def test_re_register_overwrites(self) -> None:
        """Registering the same type twice replaces the class (host plugin reload)."""
        register_node_type("recording", RecordingNode)
        register_node_type("recording", RecordingNode)
        assert factory._NODE_REGISTRY["recording"] is RecordingNode  # noqa: SLF001 — asserting the registry per AD-08

    def test_registrations_do_not_leak_between_tests(self) -> None:
        """The autouse snapshot-restore fixture keeps test registrations out (D7/AD-08)."""
        assert "recording" not in list_node_types()


class TestCreateNode:
    def test_uniform_constructor_wiring(self) -> None:
        """All five ctor arguments (key/config/inputs/outputs/deps) reach the plugin unchanged."""
        register_node_type("recording", RecordingNode)
        deps = NodeDeps()
        declared = [FieldDef(key="answer", type=FieldType.str)]
        node = create_node(
            make_definition("recording", config={"k": "v"}, inputs={"q": "hello"}, outputs=declared),
            deps=deps,
        )
        assert isinstance(node, RecordingNode)
        assert node.key == "n1"
        assert node.node_type == "recording"
        assert node.config == {"k": "v"}
        assert node.seen_inputs == {"q": "hello"}
        assert node.seen_outputs == declared
        assert node.seen_deps is deps

    def test_deps_default_to_none(self) -> None:
        """Omitting deps is legal; nodes that need a port fail with ConfigError at run time."""
        register_node_type("recording", RecordingNode)
        node = create_node(make_definition("recording"))
        assert isinstance(node, RecordingNode)
        assert node.seen_deps is None

    def test_empty_declared_outputs_become_none(self) -> None:
        """An undeclared contract must not disable a node's frozen default outputs (§4.8)."""
        register_node_type("recording", RecordingNode)
        node = create_node(make_definition("recording"))
        assert isinstance(node, RecordingNode)
        assert node.seen_outputs is None

    def test_ctor_kwargs_reach_declaring_classes_verbatim(self) -> None:
        """Workflow-level knobs are forwarded untouched (features.allow_private_networks)."""
        register_node_type("feature_aware", FeatureAwareNode)
        node = create_node(make_definition("feature_aware"), allow_private_networks=False)
        assert isinstance(node, FeatureAwareNode)
        assert node.allow_private_networks is False

    def test_ctor_kwargs_for_a_class_that_lacks_them_fail_loudly(self) -> None:
        """No probing: an undeclared knob is a TypeError, never a silently dropped switch."""
        register_node_type("recording", RecordingNode)
        with pytest.raises(TypeError, match="allow_private_networks"):
            create_node(make_definition("recording"), allow_private_networks=False)

    def test_unknown_type_raises_value_error(self) -> None:
        """The error names the type and the node key, lists registered types and hints the API."""
        register_node_type("recording", RecordingNode)
        with pytest.raises(ValueError, match="Unknown node type 'nope'") as exc_info:
            create_node(make_definition("nope", key="broken_node"))
        message = str(exc_info.value)
        assert "broken_node" in message
        assert "recording" in message
        assert "register_node_type" in message

    def test_type_lookup_is_exact(self) -> None:
        """The v1 uppercase aliases are retired: registry keys are the DSL type strings."""
        with pytest.raises(ValueError, match="Unknown node type 'LLM'"):
            create_node(make_definition("LLM"))


class TestBuiltinTypesGoThroughTheRegistry:
    """R4: no per-type branch in the factory — built-ins self-register like any plugin."""

    @pytest.mark.parametrize("node_type", ["llm", "http", "python", "react", "subworkflow"])
    def test_builtin_types_are_registered(self, node_type: str) -> None:
        """Every shipped node type is discoverable through list_node_types()."""
        assert node_type in list_node_types()

    def test_llm_node(self) -> None:
        """The llm branch is gone; the registry builds LLMNode with its v2 constructor."""
        deps = NodeDeps()
        node = create_node(
            make_definition("llm", key="ask", config={"model_name": "gpt-4o"}, inputs={"user_prompt": "hi"}),
            deps=deps,
        )
        assert isinstance(node, LLMNode)
        assert node.key == "ask"
        assert node.deps is deps
        assert node.inputs == {"user_prompt": "hi"}
        assert [field.key for field in node.outputs] == ["response", "model", "tokens"]

    def test_http_node(self) -> None:
        """HTTPNode is built from the registry with inputs and the default outputs contract."""
        node = create_node(make_definition("http", key="fetch", inputs={"url": "https://api.example.com/v1"}))
        assert isinstance(node, HTTPNode)
        assert node.key == "fetch"
        assert [field.key for field in node.outputs] == ["status_code", "url", "response"]

    def test_http_node_receives_the_workflow_ssrf_switch(self) -> None:
        """features.allow_private_networks stays a ctor knob (§4.8 keeps it out of HTTPConfig)."""
        node = create_node(
            make_definition("http", key="fetch", inputs={"url": "https://api.example.com/v1"}),
            allow_private_networks=False,
        )
        assert isinstance(node, HTTPNode)
        assert node._allow_private_networks is False  # noqa: SLF001 — asserting the threaded switch

    def test_python_node(self) -> None:
        """PythonNode needs an explicit outputs contract, which the DSL declaration supplies."""
        declared = [FieldDef(key="value", type=FieldType.int)]
        node = create_node(
            make_definition(
                "python",
                key="calc",
                config={"code": "def main(x):\n    return {'value': x}\n"},
                inputs={"x": 1},
                outputs=declared,
            )
        )
        assert isinstance(node, PythonNode)
        assert node.outputs == declared

    def test_react_node(self) -> None:
        """ReactNode is built from the registry with tools in inputs (§4.8)."""
        node = create_node(
            make_definition(
                "react",
                key="agent",
                config={"provider_ref": "acme/gpt-4o"},
                inputs={"user_prompt": "hi", "tools": ["search"]},
            )
        )
        assert isinstance(node, ReactNode)
        assert node.inputs["tools"] == ["search"]
        assert [field.key for field in node.outputs] == ["result", "messages"]

    def test_subworkflow_node(self) -> None:
        """SubWorkflowNode keeps its mapping in config and its contract empty until P4 syncs it."""
        node = create_node(
            make_definition("subworkflow", key="call", config={"workflow_id": "inner", "inputs_mapping": {}})
        )
        assert isinstance(node, SubWorkflowNode)
        assert node.outputs == []
