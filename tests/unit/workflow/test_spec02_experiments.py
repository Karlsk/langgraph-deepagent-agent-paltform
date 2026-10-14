"""Spec 02 installed-SDK experiments, with no project feature implementation."""

import json
import socket
from copy import deepcopy
from typing import Annotated, Any
from uuid import UUID

import anthropic
import httpx
import pytest
from langchain_anthropic import ChatAnthropic
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import HumanMessage
from langchain_core.outputs import LLMResult
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from typing_extensions import TypedDict

pytestmark = pytest.mark.unit

SCHEMA = {
    "title": "BusinessResult",
    "type": "object",
    "properties": {"summary": {"type": "string"}, "count": {"type": "integer"}},
    "required": ["summary", "count"],
    "additionalProperties": False,
}


class _Callbacks(BaseCallbackHandler):
    def __init__(self) -> None:
        self.started: list[UUID] = []
        self.finished: list[UUID] = []
        self.results: list[LLMResult] = []

    def on_chat_model_start(self, *args: Any, run_id: UUID, **kwargs: Any) -> None:
        self.started.append(run_id)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        self.finished.append(run_id)
        self.results.append(response)


@pytest.fixture(autouse=True)
def _forbid_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refused(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("spec02_experiment_real_network_forbidden")

    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket.socket, "connect_ex", refused)
    monkeypatch.setattr(socket, "getaddrinfo", refused)


@pytest.mark.parametrize("provider", ["openai", "anthropic"])
@pytest.mark.parametrize("content", ['{"summary":"ok","count":0}', "not-json"])
def test_native_wrapper_retains_raw_usage_callbacks_and_parsing_error(provider: str, content: str) -> None:
    """Native SDK wrappers retain consumed usage and model callbacks on parse failure."""
    requests: list[dict[str, Any]] = []
    callback = _Callbacks()

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        if provider == "openai":
            body = {
                "id": "offline",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o-2024-08-06",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": content, "refusal": None},
                        "finish_reason": "stop",
                    }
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
            model = ChatOpenAI(model="gpt-4o-2024-08-06", api_key="offline-dummy", max_retries=0, http_client=client)
            runnable = model.with_structured_output(SCHEMA, method="json_schema", include_raw=True, strict=False)
        else:
            model = ChatAnthropic(model="claude-sonnet-4-5", api_key="offline-dummy", max_retries=0, timeout=60)
            model.__dict__["_client"] = anthropic.Client(
                api_key="offline-dummy", max_retries=0, timeout=60, http_client=client
            )
            runnable = model.with_structured_output(SCHEMA, method="json_schema", include_raw=True)
        result = runnable.invoke([HumanMessage(content="offline")], config={"callbacks": [callback]})

    assert len(requests) == 1
    assert len(callback.started) == 1
    assert callback.started == callback.finished
    assert len(callback.results) == 1
    assert result["raw"].content == content
    usage = result["raw"].usage_metadata
    assert {key: usage[key] for key in ("input_tokens", "output_tokens", "total_tokens")} == {
        "input_tokens": 2,
        "output_tokens": 3,
        "total_tokens": 5,
    }
    assert "temperature" not in requests[0] and "top_p" not in requests[0]
    if provider == "openai":
        assert "max_tokens" not in requests[0] and "max_completion_tokens" not in requests[0]
        assert requests[0]["response_format"]["type"] == "json_schema"
    else:
        assert requests[0]["max_tokens"] == model.max_tokens
        assert requests[0]["output_config"]["format"]["type"] == "json_schema"
    if content == "not-json":
        assert result["parsed"] is None and result["parsing_error"] is not None
    else:
        assert result["parsed"] == {"summary": "ok", "count": 0}
        assert result["parsing_error"] is None


def test_unknown_gateway_can_make_one_json_text_request_without_native_options() -> None:
    """An unknown gateway can use a single plain JSON instruction request."""
    requests: list[dict[str, Any]] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "id": "offline",
                "object": "chat.completion",
                "created": 0,
                "model": "gpt-4o",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": '{"summary":"ok","count":0}'},
                        "finish_reason": "stop",
                    }
                ],
            },
            request=request,
        )

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = ChatOpenAI(
            model="gpt-4o",
            base_url="https://unknown.invalid/v1",
            api_key="offline-dummy",
            max_retries=0,
            http_client=client,
        )
        assert model.profile is None
        response = model.invoke([HumanMessage(content="Return JSON matching " + json.dumps(SCHEMA))])
    assert isinstance(response.content, str)
    assert json.loads(response.content) == {"summary": "ok", "count": 0}
    assert len(requests) == 1 and "response_format" not in requests[0]


def _merge_formal(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    if left.keys() & right.keys():
        raise ValueError("duplicate_formal_output")
    return deepcopy(left | right)


class _State(TypedDict):
    output: Annotated[dict[str, Any], _merge_formal]


@pytest.mark.parametrize("same_value", [True, False])
def test_native_parallel_output_reducer_rejects_duplicate_keys(same_value: bool) -> None:
    """A reducer rejects both equal and unequal duplicate field writes."""
    builder = StateGraph(_State)
    builder.add_node("a", lambda _: {"output": {"summary": "a"}})
    builder.add_node("b", lambda _: {"output": {"summary": "a" if same_value else "b"}})
    for key in ("a", "b"):
        builder.add_edge(START, key)
        builder.add_edge(key, END)
    with pytest.raises(ValueError, match="duplicate_formal_output"):
        builder.compile().invoke({"output": {}})


def test_native_distinct_fields_checkpoint_resume_and_serialization() -> None:
    """Distinct fields survive a real checkpoint resume and serde round trip."""
    builder = StateGraph(_State)
    builder.add_node("a", lambda _: {"output": {"summary": "ok"}})
    builder.add_node("b", lambda _: {"output": {"count": 0}})
    builder.add_node("pause", lambda _: interrupt("continue"))
    for key in ("a", "b"):
        builder.add_edge(START, key)
    builder.add_edge(["a", "b"], "pause")
    builder.add_edge("pause", END)
    graph = builder.compile(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": "spec02-offline"}}
    first = graph.invoke({"output": {}}, config=config)
    assert first["output"] == {"summary": "ok", "count": 0}
    assert first["__interrupt__"]
    final = graph.invoke(Command(resume={}), config=config)
    assert final["output"] == first["output"]
    serializer = JsonPlusSerializer()
    assert serializer.loads_typed(serializer.dumps_typed(final["output"])) == final["output"]
