"""Capture real SDK request messages with an in-process transport, never a provider."""

import json
from typing import Any

import httpx
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI

from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps

pytestmark = pytest.mark.unit


class _Callbacks(BaseCallbackHandler):
    def __init__(self) -> None:
        self.starts = 0

    def on_chat_model_start(self, *_args: Any, **_kwargs: Any) -> None:
        self.starts += 1


@pytest.mark.parametrize("mode", ["rows", "history", "history_text"])
def test_explicit_message_editor_contract_reaches_real_sdk(mode: str) -> None:
    """The actual transport order matches the UI's explicit-priority explanation."""
    requests: list[dict[str, Any]] = []
    callbacks = _Callbacks()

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
                        "message": {"role": "assistant", "content": "offline result"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
            },
            request=request,
        )

    history = [{"role": "user", "content": "old question"}, {"role": "assistant", "content": "old answer"}]
    state = {
        "sys": {"history": history, "history_text": "U: old question\nA: old answer", "run_id": "offline"},
        "input": {"query": 'new "question"\nline'},
        "config": {},
        "secrets": {},
        "output": {},
    }
    inputs: dict[str, Any] = {"system_prompt": "kept system", "user_prompt": "kept user"}
    if mode == "rows":
        inputs["messages"] = [
            {"role": "system", "content": "first"},
            {"role": "user", "content": "${input.query}"},
            {"role": "ai", "content": "third"},
            {"role": "assistant", "content": "fourth"},
        ]
        expected = [
            {"role": "system", "content": "first"},
            {"role": "user", "content": 'new "question"\nline'},
            {"role": "assistant", "content": "third"},
            {"role": "assistant", "content": "fourth"},
        ]
    elif mode == "history":
        inputs["messages"] = {"ref": ["sys", "history"]}
        expected = history
    else:
        inputs["user_prompt"] = "${sys.history_text}\n${input.query}"
        expected = [
            {"role": "system", "content": "kept system"},
            {"role": "user", "content": 'U: old question\nA: old answer\nnew "question"\nline'},
        ]
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        model = ChatOpenAI(model="gpt-4o", api_key="offline", max_retries=0, http_client=client)
        node = LLMNode(
            "llm",
            {"provider_ref": "offline/model", "max_retries": 0},
            inputs,
            deps=NodeDeps(chat_model_factory=lambda _ref, _overrides: model, callbacks=[callbacks]),
        )
        result = node.build_runnable().invoke(state)
    assert result["nodes__llm__outputs"]["response"] == "offline result"
    assert requests[0]["messages"] == expected
    assert len(requests) == callbacks.starts == 1
    assert inputs["system_prompt"] == "kept system"
