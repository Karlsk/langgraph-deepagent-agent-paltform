"""Business generation is one invocation, with strict values and raw audit facts."""

from __future__ import annotations

import json
import socket
import anthropic
import httpx
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any

import pytest
import tenacity
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
from pydantic import ValidationError

from app.workflow._audit import _LLM_INVOCATION, _NODE_META
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow import llm_structured
from app.workflow.models import LLMNodeError
from app.workflow.node_configs import LLMConfig
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps, NodeMeta
from app.workflow.registry import WorkflowRegistry
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit
FIELDS = [
    FieldDef(key="summary"),
    FieldDef(key="count", type="int"),
    FieldDef(key="note", required=False, default="unused"),
]


class Model:
    """One offline client records prompts/config and returns scripted responses."""

    def __init__(self, response: Any, *, profile: dict | None = None) -> None:
        """Keep only this invocation's scripted response and local capture lists."""
        self.response = response
        self.profile = profile
        self.model_name = "resolved-model"
        self.calls: list[Any] = []
        self.schemas: list[Any] = []
        self.side_effect: list[Any] = []

    def with_structured_output(self, schema: dict, **kwargs: Any) -> Model:
        self.schemas.append((schema, kwargs))
        return self

    def invoke(self, messages: Any, config: Any = None) -> Any:
        self.calls.append((messages, config))
        probe = _LLM_INVOCATION.get()
        if probe is not None:
            probe.span_id = "offline-span"
        if self.side_effect:
            response = self.side_effect.pop(0)
            if isinstance(response, BaseException):
                raise response
            return response
        return self.response


def raw(content: str = '{"summary":"ok","count":0}', model: str = "actual-model") -> AIMessage:
    """Actual LangChain message includes usage details that are not token counters."""
    return AIMessage(
        content=content,
        response_metadata={"model_name": model},
        usage_metadata={
            "input_tokens": 2,
            "output_tokens": 3,
            "total_tokens": 5,
            "input_token_details": {"cache_read": 1},
        },
    )


def node(model: Model, *, fields: list[FieldDef] = FIELDS) -> LLMNode:
    """Use the frozen host factory injection instead of any provider traffic."""
    return LLMNode(
        "generate",
        {"provider_ref": "offline/model", "output_mode": "structured", "business_schema": fields},
        {"user_prompt": "generate business result"},
        deps=NodeDeps(chat_model_factory=lambda _ref, _overrides: model, workflow_runner=None),
    )


def pool() -> VarPool:
    """No global messages or previous business result enter generation."""
    return VarPool(
        {"sys": {}, "input": {}, "config": {}, "secrets": {}, "state": {}, "output": {}}, writer_key="generate"
    )


def test_json_generation_keeps_actual_identity_usage_and_optional_absence() -> None:
    """One prompt gets a strict business object; output defaults do not invent fields."""
    model = Model(raw())
    result = node(model).execute(pool())
    assert result == {
        "result": {"summary": "ok", "count": 0},
        "model": "actual-model",
        "tokens": {"in": 2, "out": 3, "total": 5},
    }
    assert len(model.calls) == 1
    instruction = "\n".join(str(message.content) for message in model.calls[0][0])
    assert "additionalProperties" in instruction and "summary" in instruction
    assert model.schemas == []
    assert node(model).outputs[0].key == "result"


@pytest.mark.parametrize(
    "content",
    [
        '```json\n{"summary":"ok","count":0}\n```',
        '{"summary":"ok","count":0} trailing',
        '{"summary":"ok","count":0,"count":1}',
        '{"summary":"ok","count":true}',
        '{"summary":"ok"}',
        '{"summary":"ok","count":0,"extra":"sensitive-value"}',
        "[]",
        '{"summary":"ok","count":NaN}',
        '{"summary":"ok","count":1e999}',
    ],
)
def test_json_format_errors_do_not_retry_and_keep_raw_usage_and_span(content: str) -> None:
    """Generation failure is outside tenacity; consumed tokens remain auditable."""
    model = Model(raw(content))
    meta = NodeMeta()
    token = _NODE_META.set(meta)
    try:
        with pytest.raises(LLMNodeError) as error:
            node(model).execute(pool())
    finally:
        _NODE_META.reset(token)
    assert "sensitive-value" not in str(error.value)
    assert len(model.calls) == 1
    assert meta.tokens == {"in": 2, "out": 3, "total": 5} and meta.span_id == "offline-span"


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
def test_native_generation_uses_verified_adapter_and_raw_usage(monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    """Raw identity/usage are independent from parsed business values."""
    monkeypatch.setattr(llm_structured, "ChatOpenAI" if provider == "openai" else "ChatAnthropic", Model)
    model = Model(
        {"raw": raw(), "parsed": {"summary": "ok", "count": 0}, "parsing_error": None},
        profile={"structured_output": True},
    )
    result = node(model).execute(pool())
    assert result["result"] == {"summary": "ok", "count": 0} and result["tokens"]["total"] == 5
    schema, kwargs = model.schemas[0]
    assert schema["properties"]["count"]["type"] == "integer"
    expected = {"method": "json_schema", "include_raw": True}
    if provider == "openai":
        expected["strict"] = False
    assert kwargs == expected and len(model.calls) == 1


@pytest.mark.parametrize(
    "response",
    [
        {"raw": raw("not JSON"), "parsed": {"summary": "ok", "count": 0}, "parsing_error": None},
        {"raw": raw(), "parsed": {"summary": "different", "count": 0}, "parsing_error": None},
        {"raw": raw(), "parsed": None, "parsing_error": ValueError("sensitive-generated-text")},
    ],
)
def test_native_parser_cannot_relax_raw_format_or_hide_failures(
    monkeypatch: pytest.MonkeyPatch, response: dict
) -> None:
    """Never accept SDK salvage or perform a second JSON request after native failure."""
    monkeypatch.setattr(llm_structured, "ChatOpenAI", Model)
    model = Model(response, profile={"structured_output": True})
    meta = NodeMeta()
    token = _NODE_META.set(meta)
    try:
        with pytest.raises(LLMNodeError) as error:
            node(model).execute(pool())
    finally:
        _NODE_META.reset(token)
    assert "sensitive-generated-text" not in str(error.value)
    assert meta.tokens and meta.tokens["total"] == 5
    assert len(model.calls) == 1 and len(model.schemas) == 1


def test_nested_contract_validation_and_duplicate_keys_are_strict() -> None:
    """Nested optional fields remain absent; extra/type/duplicate violations are located."""
    fields = [
        FieldDef(
            key="record",
            type="object",
            fields=[FieldDef(key="count", type="int"), FieldDef(key="note", required=False, default="unused")],
        )
    ]
    result = llm_structured.decode_structured_result(raw('{"record":{"count":0}}'), fields, native=False)
    assert result.result == {"record": {"count": 0}}
    for content in (
        '{"record":{"count":true}}',
        '{"record":{"count":0,"count":1}}',
        '{"record":{"count":0,"secret":"hidden"}}',
    ):
        with pytest.raises(LLMNodeError):
            llm_structured.decode_structured_result(raw(content), fields, native=False)


def test_schema_depth_accounts_for_generated_result_wrapper() -> None:
    """No configuration promise may generate a FieldDef deeper than the DSL limit."""
    with pytest.raises(ValidationError):
        LLMConfig(
            output_mode="structured",
            business_schema=[
                FieldDef(key="a", type="object", fields=[FieldDef(key="b", type="object", fields=[FieldDef(key="c")])])
            ],
        )


def test_model_429_retries_same_strategy_and_format_never_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tenacity alone retries network failures before decoding one response."""

    class StatusError(Exception):
        status_code = 429

    monkeypatch.setattr(tenacity.nap, "sleep", lambda _seconds: None)
    model = Model(raw())
    model.side_effect = [StatusError("rate limit"), raw()]
    assert node(model).execute(pool())["result"]["count"] == 0
    assert len(model.calls) == 2


def test_concurrent_schema_identity_and_usage_are_invocation_local() -> None:
    """Two runs with different schemas/models share no parse or request state."""
    barrier = Barrier(2)

    def run(key: str) -> dict:
        model = Model(raw(json.dumps({key: key}), model=key))
        barrier.wait(timeout=5)
        return node(model, fields=[FieldDef(key=key)]).execute(pool())

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, ["first", "second"]))
    assert results[0]["model"] == "first" and results[0]["result"] == {"first": "first"}
    assert results[1]["model"] == "second" and results[1]["result"] == {"second": "second"}


def test_native_provider_rejection_has_no_json_fallback_and_does_not_leak_error_payload(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A rejected native request fails once with a safe status summary."""

    class Rejection(Exception):
        status_code = 400

    monkeypatch.setattr(llm_structured, "ChatOpenAI", Model)
    model = Model(raw(), profile={"structured_output": True})
    model.side_effect = [Rejection("provider echoed sk-sensitive-credential and business text")]
    with pytest.raises(LLMNodeError) as error:
        node(model).execute(pool())
    assert "sk-sensitive-credential" not in str(error.value)
    assert "business text" not in str(error.value)
    assert "400" in str(error.value)
    assert len(model.calls) == 1 and len(model.schemas) == 1
    captured = capsys.readouterr()
    assert "sk-sensitive-credential" not in captured.out + captured.err


def test_format_failure_logs_summary_without_generated_business_content(capsys: pytest.CaptureFixture[str]) -> None:
    """Exception trace rendering must not expose malformed generated values."""
    model = Model(raw('{"summary":"private-business-marker","count":true}'))
    with pytest.raises(LLMNodeError):
        node(model).execute(pool())
    captured = capsys.readouterr()
    assert "private-business-marker" not in captured.out + captured.err


def test_registry_format_failure_keeps_consumed_usage_without_logging_generated_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A complete failed task preserves audit counters, without console content leaks."""
    model = Model(raw('{"summary":"private-registry-marker","count":true}'))
    definition = WorkflowDefinition(
        workflow_id="structured_failure",
        entry_point="generate",
        nodes=[
            Node(
                key="generate",
                type="llm",
                config={
                    "provider_ref": "offline/model",
                    "output_mode": "structured",
                    "business_schema": [field.model_dump(mode="json") for field in FIELDS],
                },
                inputs={"user_prompt": "generate"},
            ),
            Node(
                key="out",
                type="output",
                inputs={"summary": {"ref": ["nodes", "generate", "outputs", "result", "summary"]}},
            ),
        ],
        edges=[Edge(source="generate", target="out")],
    )
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda _ref, _overrides: model, workflow_runner=None))
    registry.register_uncompiled(definition)
    result = registry.execute_workflow(definition.workflow_id, {})
    assert result.status == "failed" and "result.count" in (result.error_message or "")
    assert len(model.calls) == 1 and result.output == {}
    assert result.execution_logs[0].output_data["tokens"] == {"in": 2, "out": 3, "total": 5}
    captured = capsys.readouterr()
    assert "private-registry-marker" not in captured.out + captured.err


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
@pytest.mark.parametrize(
    "content,success",
    [
        ('{"summary":"ok","count":0}', True),
        ('{"summary":"ok","count":true}', False),
        ('{"summary":"ok","count":0,"count":1}', False),
        ('```json\n{"summary":"ok","count":0}\n```', False),
    ],
)
def test_installed_native_sdk_runtime_preserves_callbacks_and_usage_without_format_retry(
    monkeypatch: pytest.MonkeyPatch,
    provider: str,
    content: str,
    success: bool,
) -> None:
    """Actual SDK wrapper/parser and Node invocation share one guarded mock HTTP request."""

    def forbidden(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("real network forbidden")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    requests: list[dict] = []

    class Callback(BaseCallbackHandler):
        starts = 0
        ends = 0

        def on_chat_model_start(self, *_args: Any, **_kwargs: Any) -> None:
            self.starts += 1
            probe = _LLM_INVOCATION.get()
            assert probe is not None
            probe.span_id = "actual-sdk-span"

        def on_llm_end(self, *_args: Any, **_kwargs: Any) -> None:
            self.ends += 1

    callback = Callback()

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        if provider == "openai":
            body = {
                "id": "offline",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o",
                "choices": [
                    {"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}
                ],
                "usage": {"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5},
            }
        else:
            body = {
                "id": "offline",
                "type": "message",
                "role": "assistant",
                "model": "claude-sonnet-4-5",
                "content": [{"type": "text", "text": content}],
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 2, "output_tokens": 3},
            }
        return httpx.Response(200, json=body, request=request)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        if provider == "openai":
            model = ChatOpenAI(
                model="gpt-4o",
                api_key="offline",
                profile={"structured_output": True},
                max_retries=0,
                http_client=client,
            )
        else:
            model = ChatAnthropic(
                model="claude-sonnet-4-5",
                api_key="offline",
                profile={"structured_output": True},
                max_retries=0,
                timeout=60,
            )
            model.__dict__["_client"] = anthropic.Client(
                api_key="offline", max_retries=0, timeout=60, http_client=client
            )
        runtime = LLMNode(
            "generate",
            {"provider_ref": "offline/model", "output_mode": "structured", "business_schema": FIELDS},
            {"user_prompt": "generate"},
            deps=NodeDeps(
                chat_model_factory=lambda _ref, _overrides: model, workflow_runner=None, callbacks=[callback]
            ),
        )
        meta = NodeMeta()
        token = _NODE_META.set(meta)
        try:
            if success:
                assert runtime.execute(pool())["result"] == {"summary": "ok", "count": 0}
            else:
                with pytest.raises(LLMNodeError):
                    runtime.execute(pool())
        finally:
            _NODE_META.reset(token)
    assert len(requests) == callback.starts == callback.ends == 1
    assert meta.tokens == {"in": 2, "out": 3, "total": 5} and meta.span_id == "actual-sdk-span"
    assert not {"temperature", "top_p"} & requests[0].keys()


def test_text_can_preserve_inactive_schema_before_structured_activation() -> None:
    """Valid inactive FieldDef data is retained, then checked against the generated wrapper."""
    fields = [FieldDef(key="a", type="object", fields=[FieldDef(key="b", type="object", fields=[FieldDef(key="c")])])]
    assert LLMConfig(output_mode="text", business_schema=fields).business_schema == fields
    with pytest.raises(ValidationError):
        LLMConfig(output_mode="structured", business_schema=fields)


def test_native_opaque_parsed_non_json_value_fails_with_format_error() -> None:
    """Even an opaque business field must correspond to actual generated JSON."""
    fields = [FieldDef(key="payload", type="json")]
    response = {"raw": raw('{"payload":0}'), "parsed": {"payload": object()}, "parsing_error": None}
    with pytest.raises(LLMNodeError):
        llm_structured.decode_structured_result(response, fields, native=True)


def test_native_result_comes_from_detached_parsed_values_and_retains_raw_identity() -> None:
    """SDK parsing is the business-result source after independent raw verification."""
    response = {"raw": raw(), "parsed": {"count": 0, "summary": "ok"}, "parsing_error": None}
    decoded = llm_structured.decode_structured_result(response, FIELDS, native=True)
    assert list(decoded.result) == ["count", "summary"]
    assert decoded.raw is response["raw"]
    decoded.result["summary"] = "changed"
    assert response["parsed"]["summary"] == "ok"
