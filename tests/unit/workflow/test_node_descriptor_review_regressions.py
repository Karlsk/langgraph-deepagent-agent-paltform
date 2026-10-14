"""Independent review regressions: real runnable contracts and historical assembly."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.workflow.dsl import FieldDef, FieldType, Node
from app.workflow.models import ContractMismatchError
from app.workflow.node_descriptors import NodeDescriptor
from app.workflow.node_types import check_node_static
from app.workflow.nodes import factory
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps
from tests.unit.workflow.nodes.test_factory import RecordingNode

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("value", [{}, {"result": 42}])
def test_explicit_plugin_defaults_enforce_the_real_runnable(value: dict[str, Any]) -> None:
    """Catalog defaults must reject both missing and mistyped execution outputs."""

    class Plugin(RecordingNode):
        def execute(self, pool: Any) -> dict[str, Any]:
            return value

    factory.register_node_type(
        "review_plugin",
        Plugin,
        descriptor=NodeDescriptor(type="review_plugin", default_outputs=[FieldDef(key="result", type=FieldType.str)]),
    )
    runtime = factory.create_node(Node(key="p", type="review_plugin"))
    assert runtime.seen_outputs is None  # frozen constructor forwarding
    with pytest.raises(ContractMismatchError):
        runtime.build_runnable().invoke({})


def test_factory_defaults_and_constructor_use_one_registration_snapshot() -> None:
    """A constructor-triggered reload cannot mix the old class with the new descriptor."""

    class ReloadingPlugin(RecordingNode):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            factory.register_node_type(
                "review_plugin",
                RecordingNode,
                descriptor=NodeDescriptor(type="review_plugin", default_outputs=[FieldDef(key="replacement")]),
            )

    factory.register_node_type(
        "review_plugin",
        ReloadingPlugin,
        descriptor=NodeDescriptor(type="review_plugin", default_outputs=[FieldDef(key="original")]),
    )
    runtime = factory.create_node(Node(key="p", type="review_plugin"))
    assert isinstance(runtime, ReloadingPlugin)
    assert [field.key for field in runtime.outputs] == ["original"]


@pytest.mark.parametrize("provider_ref", [None, "offline/model"])
def test_historical_extra_top_p_executes_but_new_submission_is_rejected(
    provider_ref: str | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Old extra generation representation reaches the actual model boundary unchanged."""
    config = {"provider_ref": provider_ref, "extra_params": {"top_p": 0.8}}
    declaration = Node(key="emit", type="llm", config=config, inputs={"user_prompt": "historical"})
    assert any(issue.code == "NODE_PARAMETER_CONFLICT" for issue in check_node_static(declaration, mode="submission"))
    assert check_node_static(declaration, mode="snapshot") == []
    captured: list[dict[str, Any]] = []

    class Client:
        model_name = "offline-model"

        def invoke(self, messages: Any, config: Any = None) -> AIMessage:
            return AIMessage(content="historical response")

    def env_client(**kwargs: Any) -> Client:
        captured.append(kwargs)
        return Client()

    def provider_client(ref: str, overrides: dict[str, Any]) -> Client:
        assert ref == "offline/model"
        captured.append(overrides)
        return Client()

    monkeypatch.setenv("OPENAI_API_KEY", "offline-test-only")
    monkeypatch.setattr("app.workflow.nodes.llm_node.ChatOpenAI", env_client)
    runtime = LLMNode("emit", config, declaration.inputs, deps=NodeDeps(chat_model_factory=provider_client))
    result = runtime.build_runnable().invoke({})
    assert result["nodes__emit__outputs"]["response"] == "historical response"
    assert (captured[0] if provider_ref else captured[0]["model_kwargs"])["top_p"] == 0.8
