"""Request isolation and disabled event boundary regressions."""

from typing import Any
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from threading import Barrier, Event

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables.config import ensure_config, var_child_runnable_config

from app.workflow import rules
from app.workflow.nodes.python_node import run_sandboxed
from app.workflow._audit import _LOOP_ACTIVATION
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY
from app.workflow.registry import _RUN_STACK
from tests.unit.workflow.test_p6_debug_exploration import SDK, _bind, _snapshot as _exp_snapshot, offline_sdk  # noqa: F401
from tests.unit.workflow.p4_fixtures import leaf

import pytest

from app.workflow._audit import _RUN_CONTEXT
from app.workflow._events import _EVENT_SINK
from app.workflow.dsl import FieldDef, FieldType, Node, Edge, WorkflowDefinition
from app.services.workflow.node_debug import _execute_node_debug
from app.services.workflow.memory_run_recorder import MemoryRunRecorder
from tests.unit.workflow.test_single_node_execution import prepare
from tests.unit.workflow.p4_fixtures import bind_result, caller
from tests.unit.workflow.p6_debug_fixtures import debug_python
from app.workflow.nodes.factory import create_node
from app.workflow.ports import NodeDeps, RunContext

pytestmark = pytest.mark.unit


def _snapshot() -> tuple[Any, ...]:
    return (*_exp_snapshot(), _LOOP_ACTIVATION.get(), rules._DEADLINE_OBSERVED.get())


class UnsafeString:
    calls = 0

    def __str__(self) -> str:
        """Str."""
        type(self).calls += 1
        raise AssertionError("display must not stringify arbitrary output")


def test_no_sink_does_not_traverse_actual_runnable_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Removing the no-sink guard invokes unsafe __str__ in the real template."""
    node = create_node(
        Node(
            key="fetch",
            type="http",
            inputs={"url": "https://example.invalid"},
            outputs=[FieldDef(key="response", type=FieldType.json)],
        ),
        deps=NodeDeps(),
    )
    raw: dict[str, Any] = {"response": UnsafeString()}
    monkeypatch.setattr(node, "execute", lambda pool: raw)
    UnsafeString.calls = 0
    context_token = _RUN_CONTEXT.set(RunContext(run_id="root", workflow_id="draft"))
    sink_token = _EVENT_SINK.set(None)
    try:
        result = node.build_runnable().invoke({})
        assert "response" in result["nodes__fetch__outputs"]
        assert UnsafeString.calls == 0
    finally:
        _EVENT_SINK.reset(sink_token)
        _RUN_CONTEXT.reset(context_token)


def test_child_loop_no_sink_never_stringifies_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Child loop no sink never stringifies output."""
    child = WorkflowDefinition(
        workflow_id="child",
        entry_point="loop",
        outputs=[FieldDef(key="collected", type=FieldType.list)],
        nodes=[Node(key="loop", type="loop", config={"items": [1], "body": ["emit"]}), debug_python()],
        edges=[Edge(source="loop", target="END")],
    )
    bind_result(child, source="loop", bindings={"collected": {"ref": ["nodes", "loop", "outputs", "collected"]}})
    execution = prepare(caller("draft"), selected={("child", 1): child})
    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", lambda *a, **kw: {"value": UnsafeString()})
    UnsafeString.calls = 0
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success"
    assert result.outputs is None and result.result_omitted
    assert UnsafeString.calls == 0


class LocalChat(BaseChatModel):
    barrier: Any = None
    entered: Any = None
    release: Any = None
    after: Any = None
    seen: Any = None
    fail: bool = False

    @property
    def _llm_type(self) -> str:
        return "offline-single-node"

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        ctx = _RUN_CONTEXT.get()
        assert ctx is not None
        assert _EVENT_SINK.get() is None and _ANSWER_STREAM_POLICY.get() is None
        if self.seen is not None:
            self.seen.append((ctx.run_id, ctx.trace_id, _RUN_STACK.get(), ensure_config()))
        if self.barrier is not None:
            self.barrier.wait(timeout=10)
        if self.entered is not None:
            self.entered.set()
            assert self.release.wait(10)
        if self.after is not None:
            self.after()
        if self.fail:
            raise RuntimeError("offline failure")
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content=messages[-1].content,
                        usage_metadata={"input_tokens": 2, "output_tokens": 3, "total_tokens": 5},
                    )
                )
            ]
        )


class Sink:
    def __init__(self) -> None:
        """Init."""
        self.events: list = []

    def emit(self, event: Any) -> None:
        self.events.append(event)


def llm_execution(label: str = "sample") -> Any:
    """Llm execution."""
    return prepare(
        WorkflowDefinition(
            workflow_id="draft",
            entry_point="chat",
            nodes=[
                Node(
                    key="chat",
                    type="llm",
                    inputs={"user_prompt": label},
                    config={"provider_ref": "offline/model", "max_retries": 0},
                )
            ],
        )
    )


def test_overlapping_real_sdk_roots_and_all_tokens_restore(offline_sdk: SDK, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Overlapping real sdk roots and all tokens restore."""
    spans_seen: dict[str, str] = {}
    original_finish = MemoryRunRecorder.finish_node

    def observe_finish(self: Any, run_id: str, key: str, kind: Any, error: Any, meta: Any) -> None:
        spans_seen[run_id] = meta.span_id
        original_finish(self, run_id, key, kind, error, meta)

    monkeypatch.setattr(MemoryRunRecorder, "finish_node", observe_finish)
    barrier = Barrier(2)
    calls: list = []
    sink = Sink()
    executions = [llm_execution(label) for label in ("first", "second")]
    deps = NodeDeps(
        callbacks=[offline_sdk.handler, offline_sdk.handler],
        event_sink=sink,
        chat_model_factory=lambda *args: LocalChat(barrier=barrier, seen=calls),
    )

    def run(execution: Any) -> Any:
        with ExitStack() as stack:
            stack.enter_context(_bind(_EVENT_SINK, sink))
            stack.enter_context(_bind(_ANSWER_STREAM_POLICY, object()))
            stack.enter_context(_bind(_RUN_STACK, ("outer",)))
            stack.enter_context(_bind(rules._DEADLINE, -1.0))
            stack.enter_context(
                _bind(
                    var_child_runnable_config,
                    {
                        "metadata": {"check": execution.run_ctx.run_id},
                        "configurable": {"thread_id": execution.run_ctx.run_id},
                    },
                )
            )
            before = _snapshot()
            result = _execute_node_debug(execution, deps=deps, max_nesting_depth=3)
            assert all(a is b for a, b in zip(before, _snapshot(), strict=True))
            return result

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(run, executions))
    assert all(result.status == "success" for result in results)
    assert sink.events == []
    assert len(calls) == 2 and all(call[2] == ("draft",) for call in calls)
    offline_sdk.provider.force_flush()
    spans = {f"{span.context.span_id:016x}": span for span in offline_sdk.exporter.get_finished_spans()}
    for execution, result in zip(executions, results, strict=True):
        node = result.nodes[0]
        assert node.tokens == {"in": 2, "out": 3, "total": 5}
        assert spans_seen[result.run_id] in spans
        assert f"{spans[spans_seen[result.run_id]].context.trace_id:032x}" == execution.run_ctx.trace_id
        matching = [span for span in spans.values() if f"{span.context.trace_id:032x}" == execution.run_ctx.trace_id]
        generations = [span for span in matching if span.attributes.get("langfuse.observation.type") == "generation"]
        assert len(generations) == 1
        assert any(span.name == "workflow_run" for span in matching)
        call = next(c for c in calls if c[0] == result.run_id)
        assert call[3]["metadata"]["check"] == result.run_id
        assert call[3]["configurable"]["thread_id"] == result.run_id


@pytest.mark.parametrize("fail,elapsed", [(False, 3), (True, 3), (True, 1)])
def test_waits_for_sync_return_then_restores_next_request(
    monkeypatch: pytest.MonkeyPatch, fail: bool, elapsed: int
) -> None:
    """Waits for sync return then restores next request."""
    entered, release = Event(), Event()
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    execution = llm_execution()
    execution.prepared.limits.timeout_seconds = 2
    before = _snapshot()

    def work() -> tuple[Any, Any]:
        old = _snapshot()
        result = _execute_node_debug(
            execution,
            deps=NodeDeps(chat_model_factory=lambda *a: LocalChat(entered=entered, release=release, fail=fail)),
            max_nesting_depth=3,
        )
        assert all(a is b for a, b in zip(old, _snapshot(), strict=True))
        clock[0] = 10.0
        following = _execute_node_debug(prepare(leaf("next")), deps=NodeDeps(), max_nesting_depth=3)
        assert all(a is b for a, b in zip(old, _snapshot(), strict=True))
        return result, following

    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(work)
        assert entered.wait(10)
        clock[0] = 10.0 + elapsed
        assert not future.done()
        release.set()
        result, following = future.result(15)
    assert result.status == "failed"
    assert result.failure_reason == ("TIMEOUT" if elapsed >= 2 else "EXECUTION_FAILED")
    if fail:
        assert "offline failure" in result.error
    assert following.status == "success"
    assert all(a is b for a, b in zip(before, _snapshot(), strict=True))


def test_root_start_projection_consumes_total_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    """A slow real start recorder cannot renew the execution budget afterward."""
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    original = MemoryRunRecorder.start_run

    def slow_start(self: Any, ctx: RunContext) -> None:
        original(self, ctx)
        clock[0] = 12.0

    monkeypatch.setattr(MemoryRunRecorder, "start_run", slow_start)
    executions: list = []
    monkeypatch.setattr(
        "app.workflow.nodes.python_node.run_sandboxed", lambda *a, **kw: executions.append(True) or {"value": "v1"}
    )
    result = _execute_node_debug(prepare(leaf("draft"), timeout=2), deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "failed" and result.failure_reason == "TIMEOUT"
    assert executions == []
    assert len(result.runs) == 1 and result.runs[0].status == "failed"


@pytest.mark.parametrize("elapsed", [1, 3])
def test_child_exception_observes_short_deadline_before_reset(monkeypatch: pytest.MonkeyPatch, elapsed: int) -> None:
    """Child failure retains its original diagnosis and shorter deadline fact."""
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    before = _snapshot()
    child = leaf("child")
    child.nodes.append(debug_python("after"))
    child.edges = [Edge(source="emit", target="after"), Edge(source="after", target="END")]
    bind_result(child, source="after", bindings={"value": {"ref": ["nodes", "emit", "outputs", "value"]}})
    execution = prepare(caller("draft", timeout=2), selected={("child", 1): child}, timeout=600)
    original = run_sandboxed
    calls: list[bool] = []

    def fail(*args: Any, **kwargs: Any) -> dict:
        calls.append(True)
        clock[0] += elapsed
        raise RuntimeError("child original failure")

    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", fail)
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "failed"
    assert result.failure_reason == ("TIMEOUT" if elapsed >= 2 else "EXECUTION_FAILED")
    assert "child original failure" in result.error
    assert len(calls) == 1
    assert all(a is b for a, b in zip(before, _snapshot(), strict=True))
    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", original)
    following = _execute_node_debug(prepare(leaf("next")), deps=NodeDeps(), max_nesting_depth=3)
    assert following.status == "success"
    assert all(a is b for a, b in zip(before, _snapshot(), strict=True))


def test_non_debug_deadline_exception_keeps_original_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without debug observation, expired exceptional returns keep formal behavior."""
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    before = _snapshot()
    original = RuntimeError("ordinary original failure")
    with _bind(rules._DEADLINE_OBSERVED, None):
        with pytest.raises(RuntimeError) as caught:
            with rules._deadline_scope(2):
                clock[0] = 13.0
                raise original
        assert caught.value is original
    assert all(a is b for a, b in zip(before, _snapshot(), strict=True))
