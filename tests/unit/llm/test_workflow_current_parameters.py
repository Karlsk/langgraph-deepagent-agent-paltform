"""Current resource and node parameters reject ambiguous or reserved model assembly."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.models.provider import ModelConfig, Provider
from app.services.llm import llm_store, provider_service
from app.workflow.dsl import Node
from app.workflow.models import ConfigError
from app.workflow.node_types import check_node_static
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.nodes.llm_node import build_chat_client
from app.workflow.node_configs import LLMConfig
from app.workflow.ports import NodeDeps

pytestmark = pytest.mark.unit


def test_facade_normalizes_each_budget_layer_before_overriding(monkeypatch: pytest.MonkeyPatch) -> None:
    """A node's explicit zero overrides a resource alias through the real facade."""
    provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "offline"})
    model = ModelConfig(
        provider_id=1, name="model", model_id="offline-model", extra_params={"max_completion_tokens": 512}
    )

    @contextmanager
    def session() -> Iterator[object]:
        yield object()

    captured: dict[str, Any] = {}
    monkeypatch.setattr(provider_service, "_session", session)
    monkeypatch.setattr(provider_service, "load_model_config", lambda db, ref: (provider, model))
    monkeypatch.setattr(llm_store, "ChatOpenAI", lambda **kwargs: captured.update(kwargs))
    provider_service.resolve_chat_model("offline/model", {"max_tokens": 0})
    assert captured["max_completion_tokens"] == 0
    assert model.extra_params == {"max_completion_tokens": 512}


@pytest.mark.parametrize("origin", ["env", "resource", "node"])
def test_sdk_cannot_silently_drop_explicit_zero_on_unknown_gateway(
    monkeypatch: pytest.MonkeyPatch, origin: str
) -> None:
    """Real SDK construction must reject lost explicit sampling before any request."""
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    provider = Provider(
        name="offline", type="OPENAI", base_url="https://offline.invalid/v1", auth_config={"api_key": "offline"}
    )
    model = ModelConfig(
        provider_id=1,
        name="model",
        model_id="gpt-5-custom",
        extra_params={"temperature": 0} if origin == "resource" else {},
    )
    if origin == "env":
        cfg = LLMConfig(model_name="gpt-5-custom", base_url=provider.base_url, temperature=0)
        with pytest.raises(ConfigError, match="temperature"):
            build_chat_client(cfg, key="llm", deps=None)
    else:
        with pytest.raises(ValueError, match="temperature"):
            llm_store.build_chat_model(
                provider, model, workflow_overrides={} if origin == "resource" else {"temperature": 0}
            )


@pytest.mark.parametrize("origin", ["env", "resource", "node"])
def test_responses_serialization_cannot_drop_explicit_sampling(origin: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """SDK attributes alone do not prove a Responses API parameter reaches its payload."""
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    provider = Provider(
        name="offline", type="OPENAI", base_url="https://offline.invalid/v1", auth_config={"api_key": "offline"}
    )
    extra = {"temperature": 1, "use_responses_api": True}
    model = ModelConfig(
        provider_id=1, name="model", model_id="gpt-5-custom", extra_params=extra if origin == "resource" else {}
    )
    if origin == "env":
        with pytest.raises(ConfigError, match="temperature"):
            build_chat_client(
                LLMConfig(
                    model_name=model.model_id,
                    base_url=provider.base_url,
                    temperature=1,
                    extra_params={"use_responses_api": True},
                ),
                key="llm",
                deps=None,
            )
    else:
        with pytest.raises(ValueError, match="temperature"):
            llm_store.build_chat_model(provider, model, workflow_overrides={} if origin == "resource" else extra)


@pytest.mark.parametrize(
    "key",
    [
        "model",
        "model_name",
        "api_key",
        "openai_api_key",
        "anthropic_api_key",
        "base_url",
        "openai_api_base",
        "api_key_env",
        "base_url_env",
        "provider_ref",
        "max_retries",
        "retry_base_delay",
        "model_kwargs",
        "http_client",
        "http_async_client",
        "callbacks",
    ],
)
@pytest.mark.parametrize("origin", ["node", "model"])
def test_reserved_extras_reject_node_and_resource_assembly(
    key: str,
    origin: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid parameters stop before the client while immutable declarations stay intact."""
    extra = {key: "forbidden", "seed": 19}
    provider = Provider(
        name="offline",
        type="OPENAI",
        base_url="https://offline.invalid/v1",
        auth_config={"api_key": "offline-authority"},
    )
    model = ModelConfig(
        provider_id=1, name="shared", model_id="actual-offline-model", extra_params=extra if origin == "model" else {}
    )
    config = {"provider_ref": "offline/shared", "extra_params": extra if origin == "node" else {}, "max_retries": 0}
    declaration = Node(key="emit", type="llm", config=config, inputs={"user_prompt": "old prompt"})
    before_node, before_model = declaration.model_dump_json(), deepcopy(model.extra_params)
    if origin == "node":
        assert any(
            issue.code == "NODE_PARAMETER_UNSUPPORTED" and issue.path == ("config", "extra_params", key)
            for issue in check_node_static(declaration)
        )

    @contextmanager
    def session() -> Iterator[object]:
        yield object()

    class Client:
        model_name = "actual-offline-model"

        def __init__(self, **kwargs: Any) -> None:
            assert kwargs["model"] == "actual-offline-model"
            assert kwargs["base_url"] == "https://offline.invalid/v1"
            assert kwargs["api_key"].get_secret_value() == "offline-authority"
            assert kwargs["max_retries"] == 0
            assert kwargs["model_kwargs"] == {"seed": 19}

        def invoke(self, messages: Any, config: Any = None) -> AIMessage:
            assert messages[-1].content == "old prompt"
            return AIMessage(content="historical success")

    monkeypatch.setattr(provider_service, "_session", session)
    monkeypatch.setattr(provider_service, "load_model_config", lambda db, ref: (provider, model))
    monkeypatch.setattr(llm_store, "ChatOpenAI", Client)
    runtime = LLMNode(
        "emit", config, declaration.inputs, deps=NodeDeps(chat_model_factory=provider_service.resolve_chat_model)
    )
    with pytest.raises(ConfigError if origin == "node" else ValueError, match="parameter"):
        runtime.build_runnable().invoke({})
    assert declaration.model_dump_json() == before_node
    assert model.extra_params == before_model


@pytest.mark.parametrize(
    "resource_extra,explicit",
    [
        ({"max_tokens": 17, "max_completion_tokens": 23}, None),
        ({"max_tokens": 17, "max_completion_tokens": 23}, 0),
        ({"max_tokens": None, "max_completion_tokens": 23}, None),
    ],
)
def test_conflicting_resource_budget_aliases_are_rejected(
    resource_extra: dict[str, Any],
    explicit: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Node overrides cannot silently make an intrinsically invalid resource declaration valid."""
    model = ModelConfig(provider_id=1, name="model", model_id="offline-model", extra_params=resource_extra)
    provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "offline"})
    before = deepcopy(model.extra_params)
    captured: dict[str, Any] = {}
    monkeypatch.setattr(llm_store, "ChatOpenAI", lambda **kwargs: captured.update(kwargs))
    overrides: dict[str, Any] = {"temperature": 0}
    if explicit is not None:
        overrides["max_tokens"] = explicit
    with pytest.raises(ValueError, match="parameter"):
        llm_store.build_chat_model(provider, model, workflow_overrides=overrides)
    assert captured == {}
    assert model.extra_params == before


def test_real_sdk_keeps_all_explicit_zero_values_in_serialized_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unknown gateway sampling values are retained when the actual adapter can express them."""
    monkeypatch.setenv("OPENAI_API_KEY", "offline")
    cfg = LLMConfig(
        model_name="gpt-4o-custom", base_url="https://offline.invalid/v1", temperature=0, top_p=0, max_tokens=0
    )
    client = build_chat_client(cfg, key="llm", deps=None)
    payload = client._get_request_payload("offline")
    assert payload["temperature"] == payload["top_p"] == payload["max_completion_tokens"] == 0
