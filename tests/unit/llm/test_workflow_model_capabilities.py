"""Resource capabilities are explicit metadata, never inferred from a familiar model id."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from app.models.provider import ModelConfig, Provider
from app.services.llm import llm_store
from app.workflow.dsl import FieldDef, Node
from app.workflow.llm_structured import prepare_structured_invocation
from app.workflow.models import ConfigError
from app.workflow.ports import NodeDeps
from app.workflow.node_types import check_node_static
from app.workflow.nodes.llm_node import LLMConfig, build_chat_client

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("method", [None, "json", "json_schema"])
def test_resource_method_is_capability_metadata_not_a_generation_parameter(method: str | None) -> None:
    """Actual SDK construction carries a declared profile without a transport request."""
    extra = {} if method is None else {"structured_output_method": method}
    provider = Provider(
        name="offline",
        type="OPENAI_COMPATIBLE",
        base_url="https://gateway.invalid/v1",
        auth_config={"api_key": "offline"},
    )
    model = ModelConfig(provider_id=1, name="familiar", model_id="gpt-4o", extra_params=extra)
    client = llm_store.build_chat_model(provider, model, workflow_overrides={})
    assert client.profile and client.profile.get("structured_output") is (method == "json_schema")
    assert "structured_output_method" not in client.model_kwargs
    assert client.max_retries == 0
    invocation, native = prepare_structured_invocation(client, [FieldDef(key="summary")])
    assert native is (method == "json_schema") and (invocation is client) is not native


@pytest.mark.parametrize("key", ["profile", "structured_output_method", "response_format", "structured_output_format"])
def test_node_extra_cannot_override_resource_generation_strategy(key: str) -> None:
    """No executable/save bypass can turn an arbitrary extra param into capability evidence."""
    issues = check_node_static(
        Node(key="llm", type="llm", inputs={"user_prompt": "offline"}, config={"extra_params": {key: "override"}})
    )
    assert any(issue.path == ("config", "extra_params", key) for issue in issues)


def test_unknown_env_gateway_does_not_use_native_for_familiar_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """SDK profile guesses cannot override the actual environment endpoint trust boundary."""
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    client = build_chat_client(
        LLMConfig(model_name="gpt-4o", base_url="https://unknown.invalid/v1"), key="llm", deps=None
    )
    assert isinstance(client, ChatOpenAI)
    _, native = prepare_structured_invocation(client, [FieldDef(key="summary")])
    assert native is False


def test_native_capability_without_a_verified_adapter_is_explicit_failure() -> None:
    """A custom client cannot silently fall back after declaring native generation."""

    class UnknownModel:
        profile = {"structured_output": True}

        def invoke(self, _messages: Any, config: Any = None) -> AIMessage:
            raise AssertionError("must not issue a request")

    with pytest.raises(ValueError):
        prepare_structured_invocation(UnknownModel(), [FieldDef(key="summary")])


def test_workflow_override_cannot_replace_resource_capability() -> None:
    """Generation override bags cannot turn a JSON resource into a native one."""
    provider = Provider(name="offline", type="OPENAI_COMPATIBLE", auth_config={"api_key": "offline"})
    model = ModelConfig(
        provider_id=1, name="model", model_id="gpt-4o", extra_params={"structured_output_method": "json"}
    )
    with pytest.raises(ValueError, match="structured_output_method"):
        llm_store.build_chat_model(provider, model, workflow_overrides={"structured_output_method": "json_schema"})


@pytest.mark.parametrize("endpoint", ["explicit", "environment"])
def test_anthropic_custom_environment_endpoint_cannot_inherit_official_native_profile(
    monkeypatch: pytest.MonkeyPatch, endpoint: str
) -> None:
    """SDK model-name profiles are insufficient evidence for a custom endpoint."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "offline")
    monkeypatch.delenv("ANTHROPIC_API_URL", raising=False)
    monkeypatch.delenv("ANTHROPIC_BASE_URL", raising=False)
    options: dict[str, Any] = {}
    if endpoint == "explicit":
        options["base_url"] = "https://gateway.invalid"
    else:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://gateway.invalid")
    client = build_chat_client(
        LLMConfig(llm_type="anthropic", model_name="claude-sonnet-4-5", **options), key="llm", deps=None
    )
    assert client.anthropic_api_url == "https://gateway.invalid"
    _, native = prepare_structured_invocation(client, [FieldDef(key="summary")])
    assert native is False


def test_verified_anthropic_temperature_range_is_checked_before_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    """The installed SDK protocol documents an upper bound of one for Anthropic."""
    node = Node(
        key="llm", type="llm", inputs={"user_prompt": "offline"}, config={"llm_type": "anthropic", "temperature": 1.5}
    )
    issues = check_node_static(node)
    assert any(
        issue.path == ("config", "temperature") and issue.code == "NODE_PARAMETER_UNSUPPORTED" for issue in issues
    )
    with pytest.raises(ConfigError):
        build_chat_client(LLMConfig(**node.config), key="llm", deps=None)


def test_explicit_unsupported_temperature_is_not_silently_ignored() -> None:
    """A profile can reject an explicit zero; omission remains valid."""

    class UnsupportedModel:
        profile = {"temperature": False}

    deps = NodeDeps(chat_model_factory=lambda _ref, _overrides: UnsupportedModel(), workflow_runner=None)
    with pytest.raises(ConfigError, match="temperature"):
        build_chat_client(LLMConfig(provider_ref="offline/model", temperature=0), key="llm", deps=deps)
    assert isinstance(
        build_chat_client(LLMConfig(provider_ref="offline/model"), key="llm", deps=deps), UnsupportedModel
    )
