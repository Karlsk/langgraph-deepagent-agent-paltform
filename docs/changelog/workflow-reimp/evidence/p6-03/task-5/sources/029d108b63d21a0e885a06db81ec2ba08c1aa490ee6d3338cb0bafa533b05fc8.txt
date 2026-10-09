"""Only a provable outer Answer outlet may expose provider stream fragments."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Barrier, Lock
from typing import Any

import httpx
import pytest
import tenacity
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_openai import ChatOpenAI

from app.workflow._audit import _NODE_META, _RUN_CONTEXT
from app.workflow._events import use_run_event_sink
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY, _AnswerStreamPolicy, answer_stream_source
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.nodes.llm_node import LLMNode
from app.workflow.ports import NodeDeps, NodeMeta, RunContext, RunEvent
from app.workflow.registry import WorkflowRegistry
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit


def _definition(*nodes: Node, edges: list[Edge] | None = None, output_answer: bool = False) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="answer_stream_test",
        kind="chat",
        features={"streaming": True},
        entry_point=nodes[0].key,
        nodes=list(nodes),
        edges=edges or [],
        outputs=[FieldDef(key="answer")] if output_answer else [],
    )


def _llm(key: str = "reply", *, answer: bool = True) -> Node:
    return Node(
        key=key,
        type="llm",
        is_answer=answer,
        config={"provider_ref": "test/model", "max_retries": 1, "retry_base_delay": 0.001},
        inputs={"user_prompt": "hello"},
    )


@pytest.mark.parametrize(
    "definition,expected",
    [
        (_definition(_llm()), "reply"),
        (_definition(_llm(), output_answer=True), None),
        (_definition(_llm(), Node(key="after", type="assign"), edges=[Edge(source="reply", target="after")]), None),
        (_definition(Node(key="route", type="branch"), _llm(), edges=[Edge(source="route", target="reply")]), None),
        (_definition(Node(key="loop", type="loop"), _llm(), edges=[Edge(source="loop", target="reply")]), None),
        (
            _definition(Node(key="child", type="subworkflow"), _llm(), edges=[Edge(source="child", target="reply")]),
            None,
        ),
        (_definition(_llm(), _llm("other", answer=False)), None),
        (_definition(_llm(), _llm("other")), None),
        (
            _definition(
                Node(key="prepare", type="python"),
                _llm(),
                edges=[Edge(source="prepare", target="reply")],
            ),
            "reply",
        ),
        (
            _definition(
                Node(key="start", type="python"),
                _llm(),
                Node(key="side", type="python"),
                edges=[Edge(source="start", target="reply"), Edge(source="start", target="side")],
            ),
            None,
        ),
        (
            _definition(
                Node(key="start", type="python"),
                _llm(),
                edges=[Edge(source="start", target="reply", condition={"op": "truthy", "left": "${input.query}"})],
            ),
            None,
        ),
    ],
)
def test_static_answer_proof(definition: WorkflowDefinition, expected: str | None) -> None:
    """Only one unconditional outer terminal LLM can provide stream fragments."""
    assert answer_stream_source(definition) == expected


class _Sink:
    def __init__(self) -> None:
        self.events: list[RunEvent] = []

    def emit(self, event: RunEvent) -> None:
        self.events.append(event)


class _Model:
    def __init__(self, attempts: list[list[Any]]) -> None:
        self.attempts = attempts
        self.stream_calls = 0
        self.invoke_calls = 0

    def stream(self, messages: Any, config: Any = None) -> Any:
        self.stream_calls += 1
        for item in self.attempts[self.stream_calls - 1]:
            if isinstance(item, BaseException):
                raise item
            yield item

    def invoke(self, messages: Any, config: Any = None) -> AIMessage:
        self.invoke_calls += 1
        return AIMessage(content="final")


def _run(model: _Model, definition: WorkflowDefinition) -> tuple[Any, list[RunEvent]]:
    sink = _Sink()
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda *_: model))
    registry.register_workflow(definition)
    with use_run_event_sink(sink):
        result = registry.execute_workflow(definition.workflow_id, {"query": "hello", "history": []})
    return result, sink.events


def _chunks(*parts: str) -> list[AIMessageChunk]:
    return [AIMessageChunk(content=part) for part in parts]


def test_empty_and_usage_chunks_do_not_create_deltas() -> None:
    """Metadata and one complete provider text cannot masquerade as token flow."""
    model = _Model(
        [
            [
                AIMessageChunk(content=""),
                AIMessageChunk(content="", usage_metadata={"input_tokens": 2, "output_tokens": 1, "total_tokens": 3}),
                AIMessageChunk(content="abc"),
            ]
        ]
    )
    result, events = _run(model, _definition(_llm()))
    assert result.status == "success" and result.output["answer"] == "abc"
    assert [event.content for event in events if event.type == "answer_delta"] == []
    assert model.stream_calls == 1 and model.invoke_calls == 0
    assert result.execution_logs[0].output_data["tokens"] == {"in": 2, "out": 1, "total": 3}


def test_two_real_fragments_emit_with_node_identity() -> None:
    """Two provider fragments use the same activation identity as node audit."""
    model = _Model([_chunks("a", "", "b")])
    result, events = _run(model, _definition(_llm()))
    assert result.output["answer"] == "ab"
    deltas = [event for event in events if event.type == "answer_delta"]
    assert [event.content for event in deltas] == ["a", "b"]
    assert all(event.run_id == result.run_id and event.root_run_id == result.run_id for event in deltas)
    assert all(event.execution_id == deltas[0].execution_id and event.attempt == 1 for event in deltas)
    assert deltas[0].execution_id == next(event.execution_id for event in events if event.type == "node_started")


def test_unproven_answer_uses_invoke_only() -> None:
    """A marked nonterminal node retains invoke and final Answer extraction."""
    model = _Model([_chunks("a", "b")])
    result, events = _run(
        model, _definition(_llm(), _llm("after", answer=False), edges=[Edge(source="reply", target="after")])
    )
    assert model.stream_calls == 0 and model.invoke_calls == 2
    assert [event for event in events if event.type == "answer_delta"] == []
    assert result.output["answer"] == "final"


def test_retry_clears_partial_answer_before_new_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """A retry clears displayed text before the next attempt contributes."""
    monkeypatch.setattr(tenacity.nap, "sleep", lambda _: None)
    error = RuntimeError("retry")
    error.status_code = 503  # type: ignore[attr-defined]
    model = _Model([_chunks("a", "b") + [error], _chunks("x", "y")])
    result, events = _run(model, _definition(_llm()))
    assert result.status == "success" and result.output["answer"] == "xy"
    answer = [(event.type, event.content, event.attempt) for event in events if event.type.startswith("answer_")]
    assert answer == [
        ("answer_delta", "a", 1),
        ("answer_delta", "b", 1),
        ("answer_reset", None, 1),
        ("answer_delta", "x", 2),
        ("answer_delta", "y", 2),
    ]


def test_final_failure_clears_partial_answer() -> None:
    """A failed terminal attempt removes previously displayed fragments."""
    model = _Model([_chunks("a", "b") + [RuntimeError("stop")]])
    result, events = _run(model, _definition(_llm()))
    assert result.status == "failed"
    assert [event.type for event in events if event.type.startswith("answer_")] == [
        "answer_delta",
        "answer_delta",
        "answer_reset",
    ]


def test_invalid_final_answer_clears_displayed_fragments() -> None:
    """Final Answer validation failure clears provider text already displayed."""
    result, events = _run(_Model([_chunks(" ", " ")]), _definition(_llm()))
    assert result.status == "failed"
    assert [event.type for event in events if event.type.startswith("answer_")] == [
        "answer_delta",
        "answer_delta",
        "answer_reset",
    ]


def test_child_with_same_key_cannot_claim_root_answer() -> None:
    """Root policy identity excludes an identically named child invocation."""
    model = _Model([_chunks("a", "b")])
    node = LLMNode(
        "reply",
        {"provider_ref": "test/model"},
        {"user_prompt": "hello"},
        deps=NodeDeps(chat_model_factory=lambda *_: model),
    )
    policy_token = _ANSWER_STREAM_POLICY.set(_AnswerStreamPolicy("root", "reply"))
    context_token = _RUN_CONTEXT.set(
        RunContext(run_id="child", workflow_id="child", root_run_id="root", parent_run_id="root")
    )
    meta_token = _NODE_META.set(NodeMeta(execution_id="child-activation"))
    try:
        result = node.execute(VarPool({}, writer_key="reply"))
    finally:
        _NODE_META.reset(meta_token)
        _RUN_CONTEXT.reset(context_token)
        _ANSWER_STREAM_POLICY.reset(policy_token)
    assert result["response"] == "final"
    assert model.stream_calls == 0 and model.invoke_calls == 1


def test_real_chat_model_stream_keeps_one_callback_trace() -> None:
    """One selected provider stream invokes its trace callback once."""

    class Handler(BaseCallbackHandler):
        starts = 0
        ends = 0

        def on_chat_model_start(self, *_: Any, **__: Any) -> None:
            self.starts += 1

        def on_llm_end(self, *_: Any, **__: Any) -> None:
            self.ends += 1

    handler = Handler()
    model = FakeListChatModel(responses=["ab"])
    sink = _Sink()
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda *_: model, callbacks=[handler]))
    registry.register_workflow(_definition(_llm()))
    with use_run_event_sink(sink):
        result = registry.execute_workflow("answer_stream_test", {"query": "hello", "history": []})
    assert result.status == "success" and result.output["answer"] == "ab"
    assert [event.content for event in sink.events if event.type == "answer_delta"] == ["a", "b"]
    assert (handler.starts, handler.ends) == (1, 1)


def test_concurrent_root_streams_keep_separate_events() -> None:
    """Overlapping runs on one registry keep policy and sink local to each run."""
    barrier = Barrier(2)
    lock = Lock()
    labels = iter(["ab", "xy"])

    class Model:
        def __init__(self, value: str) -> None:
            self.value = value

        def stream(self, messages: Any, config: Any = None) -> Any:
            barrier.wait(timeout=5)
            yield from _chunks(*self.value)

    def factory(*_: Any) -> Model:
        with lock:
            return Model(next(labels))

    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=factory))
    registry.register_workflow(_definition(_llm()))

    def run_once() -> tuple[Any, list[RunEvent]]:
        sink = _Sink()
        with use_run_event_sink(sink):
            result = registry.execute_workflow("answer_stream_test", {"query": "hello", "history": []})
        return result, sink.events

    with ThreadPoolExecutor(max_workers=2) as workers:
        pairs = list(workers.map(lambda _: run_once(), range(2)))
    assert {result.output["answer"] for result, _ in pairs} == {"ab", "xy"}
    for result, events in pairs:
        deltas = [event for event in events if event.type == "answer_delta"]
        assert "".join(event.content or "" for event in deltas) == result.output["answer"]
        assert all(event.run_id == result.run_id for event in deltas)


def test_custom_base_url_openai_stream_requests_and_records_usage() -> None:
    """Custom OpenAI endpoints must receive include_usage for node audit and callbacks."""
    requests: list[dict[str, Any]] = []

    def sse(data: dict[str, Any]) -> str:
        return f"data: {json.dumps(data)}\n\n"

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        chunks = [
            {
                "id": "cmpl-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "offline-test",
                "choices": [{"index": 0, "delta": {"role": "assistant", "content": "a"}, "finish_reason": None}],
            },
            {
                "id": "cmpl-test",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "offline-test",
                "choices": [{"index": 0, "delta": {"content": "b"}, "finish_reason": "stop"}],
            },
        ]
        if payload.get("stream_options", {}).get("include_usage"):
            chunks.append(
                {
                    "id": "cmpl-test",
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "model": "offline-test",
                    "choices": [],
                    "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6},
                }
            )
        return httpx.Response(
            200, headers={"content-type": "text/event-stream"}, text="".join(map(sse, chunks)) + "data: [DONE]\n\n"
        )

    class UsageHandler(BaseCallbackHandler):
        def __init__(self) -> None:
            self.usages: list[Any] = []

        def on_llm_end(self, response: Any, **_: Any) -> None:
            self.usages.append(response.generations[0][0].message.usage_metadata)

    handler = UsageHandler()
    client = httpx.Client(transport=httpx.MockTransport(respond))
    model = ChatOpenAI(
        model="offline-test",
        api_key="offline-key",
        base_url="https://provider.invalid/v1",
        http_client=client,
        max_retries=0,
    )
    recorder = Recorder()
    registry = WorkflowRegistry(
        deps=NodeDeps(chat_model_factory=lambda *_: model, callbacks=[handler], event_sink=_Sink()), recorder=recorder
    )
    registry.register_workflow(_definition(_llm()))
    result = registry.execute_workflow("answer_stream_test", {"query": "hello", "history": []})
    assert result.status == "success" and result.output["answer"] == "ab"
    assert len(requests) == 1
    assert requests[0]["stream_options"] == {"include_usage": True}
    assert result.execution_logs[0].output_data["tokens"] == {"in": 4, "out": 2, "total": 6}
    assert recorder.ends[0][2] is not None and recorder.ends[0][2]["tokens"] == {"in": 4, "out": 2, "total": 6}
    assert recorder.ends[0][4].tokens == {"in": 4, "out": 2, "total": 6}
    assert len(handler.usages) == 1
    assert {key: handler.usages[0][key] for key in ("input_tokens", "output_tokens", "total_tokens")} == {
        "input_tokens": 4,
        "output_tokens": 2,
        "total_tokens": 6,
    }


@pytest.mark.parametrize("streaming,sink_mode", [(False, "none"), (False, "scoped"), (False, "static"), (True, "none")])
def test_ordinary_chat_keeps_invoke_only_model_compatibility(streaming: bool, sink_mode: str) -> None:
    """A stream capability alone or a progress sink alone cannot require model.stream."""

    class InvokeOnly:
        def __init__(self) -> None:
            self.calls = 0

        def invoke(self, messages: Any, config: Any = None) -> AIMessage:
            self.calls += 1
            return AIMessage(content="previously supported answer")

    model = InvokeOnly()
    sink = _Sink()
    definition = _definition(_llm())
    definition.features.streaming = streaming
    registry = WorkflowRegistry(
        deps=NodeDeps(chat_model_factory=lambda *_: model, event_sink=sink if sink_mode == "static" else None)
    )
    registry.register_workflow(definition)
    with use_run_event_sink(sink) if sink_mode == "scoped" else nullcontext():
        result = registry.execute_workflow(definition.workflow_id, {"query": "hello", "history": []})
    assert result.status == "success", result.error_message
    assert result.output["answer"] == "previously supported answer"
    assert model.calls == 1
    assert not any(event.type.startswith("answer_") for event in sink.events)
    if sink_mode != "none":
        assert [event.type for event in sink.events] == ["run_started", "node_started", "node_finished", "run_finished"]


@pytest.mark.parametrize("outcome", ["success", "provider_failure", "invalid_answer"])
def test_enabled_static_sink_receives_genuine_answer_stream(outcome: str) -> None:
    """Explicitly injected direct/CLI delivery streams just like a scoped host sink."""
    chunks: list[Any] = _chunks(" ", " ") if outcome == "invalid_answer" else _chunks("a", "b")
    if outcome == "provider_failure":
        chunks.append(RuntimeError("provider failed"))
    model = _Model([chunks])
    sink = _Sink()
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda *_: model, event_sink=sink))
    registry.register_workflow(_definition(_llm()))
    result = registry.execute_workflow("answer_stream_test", {"query": "hello", "history": []})
    assert (model.stream_calls, model.invoke_calls) == (1, 0)
    answer_events = [event for event in sink.events if event.type.startswith("answer_")]
    assert [event.content for event in answer_events[:2]] == ([" ", " "] if outcome == "invalid_answer" else ["a", "b"])
    if outcome == "success":
        assert result.status == "success" and result.output["answer"] == "ab"
        assert [event.type for event in answer_events] == ["answer_delta", "answer_delta"]
    else:
        assert result.status == "failed"
        assert [event.type for event in answer_events] == ["answer_delta", "answer_delta", "answer_reset"]
