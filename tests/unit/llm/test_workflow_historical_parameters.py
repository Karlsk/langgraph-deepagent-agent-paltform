"""S01-11/13: historical provider extras cannot reject execution or override assembly."""

from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.models.provider import ModelConfig, Provider
from app.services.llm import llm_store, provider_service
from app.workflow.dsl import Node
from app.workflow.node_types import check_node_static
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps

pytestmark = pytest.mark.unit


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
def test_historical_reserved_extras_execute_through_facade_without_overriding_assembly(
    key: str,
    origin: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real facade/store/runnable path preserves old execution and resource authority."""
    extra = {key: "legacy-unused", "seed": 19}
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
            for issue in check_node_static(declaration, mode="submission")
        )
    assert check_node_static(declaration, mode="snapshot") == []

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
    assert runtime.build_runnable().invoke({})["nodes__emit__outputs"]["response"] == "historical success"
    assert declaration.model_dump_json() == before_node
    assert model.extra_params == before_model


@pytest.mark.parametrize(
    "legacy,explicit,want",
    [
        ({"max_tokens": 17, "max_completion_tokens": 23}, None, 17),
        ({"max_tokens": 17, "max_completion_tokens": 23}, 0, 0),
        ({"max_tokens": None, "max_completion_tokens": 23}, None, 23),
    ],
)
def test_historical_token_aliases_have_one_effective_budget(
    legacy: dict[str, Any],
    explicit: int | None,
    want: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Original max_tokens mapping wins, including zero, without new runtime conflict rejection."""
    model = ModelConfig(provider_id=1, name="model", model_id="offline-model", extra_params=legacy)
    provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "offline"})
    before = deepcopy(model.extra_params)
    captured: dict[str, Any] = {}
    monkeypatch.setattr(llm_store, "ChatOpenAI", lambda **kwargs: captured.update(kwargs))
    overrides: dict[str, Any] = {"temperature": 0}
    if explicit is not None:
        overrides["max_tokens"] = explicit
    llm_store.build_chat_model(provider, model, workflow_overrides=overrides)
    assert captured["max_completion_tokens"] == want
    assert captured["model_kwargs"] == {}
    assert captured["temperature"] == 0 and captured["max_retries"] == 0
    assert model.extra_params == before
