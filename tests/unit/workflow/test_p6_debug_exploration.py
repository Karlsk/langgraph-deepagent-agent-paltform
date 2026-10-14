"""EXP-P6-02: existing templates and genuine offline SDK, no debug product API.

Each assertion characterizes a boundary needed by the future private executor.
Only the provider transport and SDK exporter are fake; Runnable, callbacks,
registry, resolver, output gate and child graphs are the installed real code.
"""

import asyncio
import json
import logging
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from importlib.metadata import version
from threading import Barrier, Event, Lock, get_ident
from typing import Any
from uuid import UUID

import httpx
import langfuse._client.resource_manager as resource_manager
import langfuse._client.span_processor as span_processor
import opentelemetry.trace as otel_trace
import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from langchain_core.runnables.config import ensure_config, var_child_runnable_config
from langfuse import Langfuse
from langfuse._client.get_client import _current_public_key
from langfuse._client.resource_manager import LangfuseResourceManager
from opentelemetry import context as otel_context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from rich.console import Console

from app.core.config import settings
from app.core.workflow_tracing import WorkflowCallbackHandler, _mask_workflow_observation, _workflow_trace
from app.workflow import rules
from app.workflow._audit import _LLM_INVOCATION, _LOOP_AUDIT, _NODE_META, _RUN_CONTEXT
from app.workflow._callbacks import _invocation_config
from app.workflow._events import _EVENT_SINK
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY
from tests.unit.workflow.p4_fixtures import bind_result
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.graph_builder import build_initial_state
from app.workflow.nodes.base import _RUN_COLLECTOR
from app.workflow.nodes.factory import create_node
from app.workflow.nodes.loop_node import LoopNode, cursor_channel_for
from app.workflow.outputs_contract import _ANSWER_COLLECTOR
from app.workflow.ports import NodeDeps, NodeMeta, RunContext
from app.workflow.registry import _ACTIVE_DEFINITION, _RUN_STACK, _SELECTED_VERSIONS, RunLogCollector, WorkflowRegistry
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit

_CONTEXTS = (
    _RUN_CONTEXT,
    _RUN_STACK,
    _ACTIVE_DEFINITION,
    _SELECTED_VERSIONS,
    _RUN_COLLECTOR,
    _NODE_META,
    _LLM_INVOCATION,
    _LOOP_AUDIT,
    _ANSWER_COLLECTOR,
    _ANSWER_STREAM_POLICY,
    _EVENT_SINK,
    rules._DEADLINE,
    var_child_runnable_config,
    _current_public_key,
)


def _snapshot() -> tuple[Any, ...]:
    return (*(context.get() for context in _CONTEXTS), otel_context.get_current())


@contextmanager
def _bind(context: ContextVar, value: Any) -> Iterator[None]:
    token = context.set(value)
    try:
        yield
    finally:
        context.reset(token)


class Capture(Recorder):
    """Capture real finish arguments and context without any persistence."""

    def __init__(self) -> None:
        """Create a thread-safe in-memory observation log."""
        super().__init__()
        self.contexts: list[tuple[RunContext, tuple[str, ...], WorkflowDefinition, float | None, int]] = []
        self._lock = Lock()

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta) -> None:
        with self._lock:
            super().finish_node(run_id, node_key, outputs, error, meta)
            ctx, definition = _RUN_CONTEXT.get(), _ACTIVE_DEFINITION.get()
            assert ctx is not None and definition is not None
            self.contexts.append(
                (deepcopy(ctx), _RUN_STACK.get(), definition.model_copy(deep=True), rules._DEADLINE.get(), get_ident())
            )


class CallbackCapture(BaseCallbackHandler):
    """Observe manager-driven model calls; never dispatch callbacks manually."""

    def __init__(self) -> None:
        """Capture only callbacks delivered by the real manager."""
        self.starts: list[tuple[UUID, UUID | None]] = []
        self.metadata: list[dict] = []

    def on_chat_model_start(
        self, serialized: Any, messages: Any, *, run_id: UUID, parent_run_id: UUID | None = None, **kwargs: Any
    ) -> None:
        self.starts.append((run_id, parent_run_id))
        self.metadata.append(kwargs.get("metadata", {}))


class OfflineChat(BaseChatModel):
    """Real BaseChatModel chain; the sole fake layer is model generation."""

    barrier: Any = None
    after_generate: Callable[[], None] | None = None
    fail: bool = False
    entered: Any = None
    release: Any = None
    model_name: str = "offline-p6-02"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {"model_name": self.model_name}

    @property
    def _llm_type(self) -> str:
        return "p6-02-offline"

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        ctx = _RUN_CONTEXT.get()
        assert ctx is not None and ctx.mode == "single_node"
        assert _RUN_STACK.get()[0] == "draft"
        assert _ACTIVE_DEFINITION.get() is not None
        assert _LLM_INVOCATION.get() is not None
        config = ensure_config()
        assert config["configurable"]["thread_id"] == ctx.root_run_id
        assert config["metadata"]["probe"] == ctx.root_run_id
        if self.barrier is not None:
            self.barrier.wait(timeout=10)
        if self.entered is not None:
            self.entered.set()
            assert self.release.wait(timeout=10)
        if self.fail:
            raise RuntimeError("offline provider failure")
        text = str(messages[-1].content)
        index = int(text.rsplit("=", 1)[-1])
        if self.after_generate is not None:
            self.after_generate()
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content=text,
                        usage_metadata={
                            "input_tokens": 2 + index,
                            "output_tokens": 3 + index,
                            "total_tokens": 5 + 2 * index,
                        },
                    )
                )
            ]
        )


@dataclass
class SDK:
    exporter: InMemorySpanExporter
    provider: TracerProvider
    handler: WorkflowCallbackHandler
    client: Langfuse


@pytest.fixture()
def offline_sdk(monkeypatch: pytest.MonkeyPatch) -> Iterator[SDK]:
    """Install exporter and HTTP transport before enabling the genuine SDK."""
    exporter, provider = InMemorySpanExporter(), TracerProvider()
    owned_instances: dict[str, LangfuseResourceManager] = {}
    owned_resources: list[LangfuseResourceManager] = []
    initialize = LangfuseResourceManager._initialize_instance

    def initialize_owned(resource: LangfuseResourceManager, **kwargs: Any) -> None:
        # Own the instance before the SDK can fail while starting consumers.
        if LangfuseResourceManager._instances is owned_instances:
            owned_resources.append(resource)
        initialize(resource, **kwargs)

    monkeypatch.setattr(LangfuseResourceManager, "_instances", owned_instances)
    monkeypatch.setattr(LangfuseResourceManager, "_initialize_instance", initialize_owned)
    monkeypatch.setattr(otel_trace, "_TRACER_PROVIDER", provider)
    monkeypatch.setattr(span_processor, "OTLPSpanExporter", lambda **_: exporter)
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"data": []}))
    with ExitStack() as cleanup:
        cleanup.callback(provider.shutdown)
        http_client = cleanup.enter_context(httpx.Client(transport=transport))
        monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "true")
        monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-p6-02-offline")
        monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-p6-02-offline")
        monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", True)
        monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "pk-p6-02-offline")
        try:
            client = Langfuse(
                public_key="pk-p6-02-offline",
                base_url="http://127.0.0.1:9",
                httpx_client=http_client,
                tracer_provider=provider,
                mask=_mask_workflow_observation,
                flush_interval=0.1,
            )
            yield SDK(exporter, provider, WorkflowCallbackHandler(public_key="pk-p6-02-offline"), client)
        finally:
            # SDK 3.9.1 resource.shutdown omits prompt cache and async HTTP.
            # ExitStack runs every owned cleanup even if another callback fails.
            for resource in owned_resources:
                if hasattr(resource, "async_api"):
                    cleanup.callback(_close_async_client, resource.async_api._client_wrapper.httpx_client.httpx_client)
                if hasattr(resource, "prompt_cache"):
                    cleanup.callback(resource.prompt_cache._task_manager.shutdown)
                for consumer in [
                    *getattr(resource, "_media_upload_consumers", []),
                    *getattr(resource, "_ingestion_consumers", []),
                ]:
                    cleanup.callback(consumer.join)
                    cleanup.callback(consumer.pause)
                if hasattr(resource, "_media_upload_consumers") and hasattr(resource, "_ingestion_consumers"):
                    cleanup.callback(resource.shutdown)
            cleanup.callback(provider.force_flush)


def _close_async_client(client: httpx.AsyncClient) -> None:
    asyncio.run(client.aclose())


@pytest.mark.parametrize(
    "exit_mode",
    [
        "normal",
        "body_failure",
        "client_failure",
        "handler_failure",
        "resource_failure",
        "flush_failure",
        "resource_flush_failure",
    ],
)
def test_offline_sdk_closes_owned_consumers_and_clients_on_every_exit(
    request: pytest.FixtureRequest, exit_mode: str
) -> None:
    """Leaked real SDK consumers/clients or closing an existing SDK fails."""
    original_sdk = request.getfixturevalue("offline_sdk")
    original_instances = LangfuseResourceManager._instances
    original_resource = original_sdk.client._resources
    original_consumers = [
        *original_resource.prompt_cache._task_manager._consumers,
        *original_resource._media_upload_consumers,
        *original_resource._ingestion_consumers,
    ]
    owned: list[Any] = []
    initialize = Langfuse.__init__
    resource_initialize = LangfuseResourceManager._initialize_instance
    handler_initialize = WorkflowCallbackHandler.__init__
    failure = RuntimeError("offline fixture exit regression")

    def capture_client(client: Langfuse, *args: Any, **kwargs: Any) -> None:
        initialize(client, *args, **kwargs)
        if exit_mode == "client_failure":
            raise failure

    def capture_resource(resource: Any, **kwargs: Any) -> None:
        owned.append(resource)
        resource_initialize(resource, **kwargs)

    def fail_score_consumer(*args: Any, **kwargs: Any) -> None:
        raise failure

    def fail_handler(handler: WorkflowCallbackHandler, *args: Any, **kwargs: Any) -> None:
        handler_initialize(handler, *args, **kwargs)
        raise failure

    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(Langfuse, "__init__", capture_client)
            patch.setattr(LangfuseResourceManager, "_initialize_instance", capture_resource)
            if exit_mode == "handler_failure":
                patch.setattr(WorkflowCallbackHandler, "__init__", fail_handler)
            if exit_mode == "resource_failure":
                patch.setattr(resource_manager.ScoreIngestionConsumer, "__init__", fail_score_consumer)
            generator = offline_sdk.__wrapped__(patch)
            if exit_mode in {"client_failure", "handler_failure", "resource_failure"}:
                with pytest.raises(RuntimeError, match="offline fixture exit regression"):
                    next(generator)
            else:
                sdk = next(generator)
                if exit_mode in {"flush_failure", "resource_flush_failure"}:
                    flush = sdk.provider.force_flush
                    flushes = 0

                    def fail_first_flush(*args: Any, **kwargs: Any) -> Any:
                        nonlocal flushes
                        flushes += 1
                        if flushes == (1 if exit_mode == "flush_failure" else 2):
                            raise failure
                        return flush(*args, **kwargs)

                    patch.setattr(sdk.provider, "force_flush", fail_first_flush)
                if exit_mode == "normal":
                    generator.close()
                else:
                    with pytest.raises(RuntimeError, match="offline fixture exit regression"):
                        generator.throw(failure) if exit_mode == "body_failure" else generator.close()
            assert len(owned) == 1
            resource = owned[0]
            consumers = [
                *resource.prompt_cache._task_manager._consumers,
                *resource._media_upload_consumers,
                *resource._ingestion_consumers,
            ]
            assert consumers and all(not consumer.is_alive() for consumer in consumers)
            assert resource.httpx_client.is_closed
            assert resource.async_api._client_wrapper.httpx_client.httpx_client.is_closed
        assert LangfuseResourceManager._instances is original_instances
        assert original_instances["pk-p6-02-offline"] is original_resource
        assert all(consumer.is_alive() for consumer in original_consumers)
        assert not original_resource.httpx_client.is_closed
        assert not original_resource.async_api._client_wrapper.httpx_client.httpx_client.is_closed
        Console().print_json(data={"sdk_exit": exit_mode, "owned_consumers_alive": [c.is_alive() for c in consumers]})
    finally:
        # RED must also release the deliberately exposed leak before process exit.
        for resource in owned:
            resource.prompt_cache._task_manager.shutdown()
            resource.shutdown()
            asyncio.run(resource.async_api._client_wrapper.httpx_client.httpx_client.aclose())


def _definition(node: Node, *, body: bool = False) -> WorkflowDefinition:
    nodes = [node]
    if body:
        nodes.insert(0, Node(key="loop", type="loop", config={"body": [node.key], "items": ["sample"]}))
    return WorkflowDefinition(
        workflow_id="draft",
        entry_point="loop" if body else node.key,
        nodes=nodes,
        edges=[Edge(source="loop" if body else node.key, target="END")],
    )


def test_successful_root_records_two_sdk_invalid_span_warnings(
    offline_sdk: SDK, caplog: pytest.LogCaptureFixture
) -> None:
    """Characterize the unchanged root ID lookup before its first SDK span."""
    caplog.set_level(logging.WARNING, logger="langfuse")
    node = Node(
        key="llm",
        type="llm",
        inputs={"user_prompt": "index=0"},
        config={"provider_ref": "offline/model", "max_retries": 0},
    )
    deps = NodeDeps(recorder=Capture(), callbacks=[offline_sdk.handler], chat_model_factory=lambda *_: OfflineChat())

    def work() -> dict:
        assert otel_trace.get_current_span() is otel_trace.INVALID_SPAN
        return _invoke_target(_definition(node), "llm", deps)

    with ThreadPoolExecutor(max_workers=1) as worker:
        result = worker.submit(work).result(15)
    assert result["nodes__llm__outputs"]["response"] == "index=0"
    warnings = [record for record in caplog.records if record.name == "langfuse" and record.levelno >= logging.WARNING]
    assert len(warnings) == 2
    assert all(
        record.levelno == logging.WARNING and "No active span in current context" in record.getMessage()
        for record in warnings
    )
    offline_sdk.provider.force_flush()
    assert any(span.name == "workflow_run" for span in offline_sdk.exporter.get_finished_spans())
    Console().print_json(
        data={
            "successful_root_sdk_warning_count": len(warnings),
            "warnings": [record.getMessage() for record in warnings],
        }
    )


def _invoke_target(
    definition: WorkflowDefinition,
    key: str,
    deps: NodeDeps,
    *,
    label: str = "a",
    index: int | None = None,
    item: Any = None,
    while_body: bool = False,
    versions: dict[tuple[str, int], WorkflowDefinition] | None = None,
    registry: WorkflowRegistry | None = None,
    timeout: int = 600,
) -> dict:
    """Probe-only root scope around the unchanged production Runnable template."""
    before = _snapshot()
    registry = registry or WorkflowRegistry(deps=deps, recorder=deps.recorder)
    facts = versions or {(definition.workflow_id, definition.version): definition}
    collector = RunLogCollector(label)
    ctx = RunContext(run_id=label, workflow_id="draft", mode="single_node", root_run_id=label, trace_id=label * 32)
    try:
        with (
            _workflow_trace("draft", ctx) as traced,
            registry._selected_versions(facts, root=("draft", definition.version)),
            ExitStack() as scope,
        ):
            for context, value in (
                (_RUN_CONTEXT, traced),
                (_RUN_STACK, ("draft",)),
                (_ACTIVE_DEFINITION, definition),
                (_RUN_COLLECTOR, collector),
            ):
                scope.enter_context(_bind(context, value))
            scope.enter_context(rules._deadline_scope(timeout))
            node_def = next(node for node in definition.nodes if node.key == key)
            node = create_node(node_def, deps=registry._deps)
            node._audit_inputs = deepcopy(node_def.inputs)
            initial = build_initial_state(definition, {}, secrets_env={})
            initial["sys"].update(run_id=label, trace_id=traced.trace_id)
            if index is not None:
                channel = cursor_channel_for("loop")
                node._audit_loop_channel = channel
                initial[channel] = {"index": index + 1}
                if not while_body:
                    initial[channel]["item"] = item
                loop = LoopNode("loop", {"body": [key], "items": ["sample"]})
                initial = loop._iteration_view(initial)
            config = _invocation_config(deps.callbacks)
            config.update(run_name="debug_parent", metadata={"probe": label}, configurable={"thread_id": label})
            return RunnableLambda(lambda _: node.build_runnable().invoke(initial, config={"run_name": key})).invoke(
                {}, config=config
            )
    finally:
        after = _snapshot()
        assert len(before) == len(after)
        assert all(old is new for old, new in zip(before, after, strict=True)), "request contexts or OTel scope leaked"
        Console().print_json(
            data={
                "run": label,
                "restored_contexts": [context.name for context in _CONTEXTS],
                "otel_context_restored": before[-1] is after[-1],
            }
        )


@pytest.mark.parametrize("node_type", ["python", "llm"])
@pytest.mark.parametrize("while_body", [False, True])
def test_real_runnable_body_identity(offline_sdk: SDK, node_type: str, while_body: bool) -> None:
    """Off-by-one metadata, missing execution identity or lost worker mode fails."""
    recorder = Capture()
    inputs = {"index": {"ref": ["sys", "iteration_index"]}}
    if not while_body:
        inputs["item"] = {"ref": ["sys", "iteration_item"]}
    if node_type == "python":
        code = "def main(index" + (", item" if not while_body else "") + "):\n    return {'index': index}"
        node = Node(
            key="selected",
            type="python",
            inputs=inputs,
            outputs=[FieldDef(key="index", type=FieldType.int)],
            config={"code": code, "sandboxed": False},
        )
    else:
        node = Node(
            key="selected",
            type="llm",
            inputs={"user_prompt": "index=${sys.iteration_index}"},
            config={"provider_ref": "offline/model", "max_retries": 0},
        )
    deps = NodeDeps(recorder=recorder, callbacks=[offline_sdk.handler], chat_model_factory=lambda *_: OfflineChat())
    definition = _definition(node, body=True)
    if while_body:
        definition.nodes[0].config = {
            "body": ["selected"],
            "while": {"op": "truthy", "left": True},
            "max_iterations": 2,
        }

    def work() -> dict:
        original_context = RunContext("sentinel", "sentinel")
        original_stack = ("sentinel",)
        with _bind(_RUN_CONTEXT, original_context), _bind(_RUN_STACK, original_stack):
            result = _invoke_target(
                definition, "selected", deps, index=0, item={"literal": "${input.untouched}"}, while_body=while_body
            )
            assert _RUN_CONTEXT.get() is original_context
            assert _RUN_STACK.get() == original_stack
            return result

    with ThreadPoolExecutor(max_workers=1) as worker:
        result = worker.submit(work).result(15)
    recorded_meta = recorder.ends[0][4]
    recorded_ctx = recorder.contexts[0][0]
    assert recorded_meta.iteration_index == 0
    assert recorded_meta.execution_id is not None
    assert recorded_ctx.mode == "single_node"
    assert recorder.ends[0][3] is None
    assert recorder.contexts[0][4] != get_ident()
    expected_inputs = {"index": 0} if node_type == "python" else {"user_prompt": "index=0"}
    if node_type == "python" and not while_body:
        expected_inputs["item"] = {"literal": "${input.untouched}"}
    assert recorder.nodes[0][3] == expected_inputs
    assert result["nodes__selected__outputs"] == (
        {"index": 0}
        if node_type == "python"
        # Spec 01 approved identity correction: use the resolved client, not the config hint.
        else {"response": "index=0", "model": "offline-p6-02", "tokens": {"in": 2, "out": 3, "total": 5}}
    )
    assert [end[1] for end in recorder.ends] == ["selected"]  # loop container never invoked


def test_overlapping_real_sdk_roots_keep_callbacks_spans_and_tokens(
    offline_sdk: SDK, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Wrong callback merge, cross-root span/usage or lost thread context fails."""
    recorder, extra = Capture(), CallbackCapture()
    monkeypatch.setattr(rules, "_monotonic", lambda: 10.0)
    barrier = Barrier(2)
    deps = NodeDeps(
        recorder=recorder,
        callbacks=[offline_sdk.handler, extra, offline_sdk.handler, extra],
        chat_model_factory=lambda *_: OfflineChat(barrier=barrier),
    )

    def work(label: str, index: int) -> dict:
        node = Node(
            key="llm",
            type="llm",
            inputs={"user_prompt": f"index={index}"},
            config={"provider_ref": "offline/model", "max_retries": 0},
        )
        return _invoke_target(_definition(node), "llm", deps, label=label, timeout=5 if label == "a" else 10)

    with ThreadPoolExecutor(max_workers=2) as workers:
        a, b = workers.submit(work, "a", 0), workers.submit(work, "b", 1)
        assert a.result(15)["nodes__llm__outputs"]["response"] == "index=0"
        assert b.result(15)["nodes__llm__outputs"]["response"] == "index=1"
    offline_sdk.provider.force_flush()
    spans = {f"{span.context.span_id:016x}": span for span in offline_sdk.exporter.get_finished_spans()}
    Console().print_json(
        data={
            "spans": [
                {
                    "name": span.name,
                    "span": f"{span.context.span_id:016x}",
                    "parent": f"{span.parent.span_id:016x}" if span.parent else None,
                    "trace": f"{span.context.trace_id:032x}",
                }
                for span in spans.values()
            ]
        }
    )
    generations = [span for span in spans.values() if span.attributes.get("langfuse.observation.type") == "generation"]
    assert len(generations) == len(extra.starts) == 2
    assert all(parent is not None for _, parent in extra.starts)
    assert len({run_id for run_id, _ in extra.starts}) == 2
    assert {metadata["probe"] for metadata in extra.metadata} == {"a", "b"}
    for label, _, _, error, meta in recorder.ends:
        assert error is None and meta.span_id in spans
        span = spans[meta.span_id]
        index = {"a": 0, "b": 1}[label]
        assert f"{span.context.trace_id:032x}" == label * 32
        assert meta.tokens == {"in": 2 + index, "out": 3 + index, "total": 5 + 2 * index}
        assert json.loads(span.attributes["langfuse.observation.usage_details"]) == {
            "input": 2 + index,
            "output": 3 + index,
            "total": 5 + 2 * index,
        }
        ancestry = []
        while span.parent and f"{span.parent.span_id:016x}" in spans:
            span = spans[f"{span.parent.span_id:016x}"]
            ancestry.append(span.name)
        assert "llm" in ancestry and "debug_parent" in ancestry and "workflow_run" in ancestry
    assert len({meta.span_id for *_, meta in recorder.ends}) == 2
    assert {ctx.run_id: deadline for ctx, _, _, deadline, _ in recorder.contexts} == {"a": 15.0, "b": 20.0}
    Console().print_json(
        data={
            "overlapping_roots": [
                {"run_id": row[0], "span_id": row[4].span_id, "tokens": row[4].tokens} for row in recorder.ends
            ],
            "all_contexts_restored": True,
        }
    )


@pytest.mark.parametrize("failure", ["provider", "soft_timeout"])
def test_failure_and_soft_timeout_restore_before_next_worker_call(
    offline_sdk: SDK, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    """Late results cannot publish success, and failure cannot poison the worker."""
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    recorder = Capture()

    def expire() -> None:
        clock[0] = 15.0

    deps = NodeDeps(
        recorder=recorder,
        callbacks=[offline_sdk.handler],
        chat_model_factory=lambda *_: OfflineChat(
            fail=failure == "provider", after_generate=expire if failure == "soft_timeout" else None
        ),
    )
    node = Node(
        key="llm",
        type="llm",
        inputs={"user_prompt": "index=0"},
        config={"provider_ref": "offline/model", "max_retries": 0},
    )

    def failing() -> None:
        with pytest.raises(
            Exception, match="deadline exceeded" if failure == "soft_timeout" else "offline provider failure"
        ):
            _invoke_target(_definition(node), "llm", deps, timeout=5)

    with ThreadPoolExecutor(max_workers=1) as workers:
        workers.submit(failing).result(15)
        clock[0] = 20
        healthy = NodeDeps(
            recorder=recorder, callbacks=[offline_sdk.handler], chat_model_factory=lambda *_: OfflineChat()
        )
        result = workers.submit(_invoke_target, _definition(node), "llm", healthy, label="b", timeout=5).result(15)
    assert result["nodes__llm__outputs"]["response"] == "index=0"
    assert len(recorder.ends) == 2
    assert recorder.ends[0][3] is not None and recorder.ends[1][3] is None
    assert recorder.ends[0][4].execution_id != recorder.ends[1][4].execution_id
    assert recorder.ends[1][4].tokens == {"in": 2, "out": 3, "total": 5}
    assert recorder.ends[1][4].span_id != recorder.ends[0][4].span_id
    if failure == "soft_timeout":
        assert recorder.ends[0][2]["response"] == "index=0"  # real return retained as diagnostic only
        assert recorder.ends[0][4].tokens == {"in": 2, "out": 3, "total": 5}
    else:
        assert recorder.ends[0][4].tokens is None


@pytest.mark.parametrize("parallel", [False, True])
def test_selected_pin_runs_real_nested_task_and_loop(
    parallel: bool, offline_sdk: SDK, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Latest fallback, parent identity loss or inherited root body cursor fails."""
    recorder = Capture()
    monkeypatch.setattr(rules, "_monotonic", lambda: 10.0)
    field = FieldDef(key="value", type=FieldType.str)
    leaf = WorkflowDefinition(
        workflow_id="leaf",
        version=3,
        inputs=[FieldDef(key="marker"), FieldDef(key="index", type=FieldType.int)],
        outputs=[field],
        entry_point="emit",
        nodes=[
            Node(
                key="emit",
                type="python",
                inputs={"marker": {"ref": ["input", "marker"]}, "index": {"ref": ["input", "index"]}},
                config={
                    "sandboxed": False,
                    "code": "def main(marker, index):\n    return {'value': marker + str(index)}",
                },
                outputs=[field],
            )
        ],
        edges=[Edge(source="emit", target="END")],
    )
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        inputs=[FieldDef(key="marker")],
        outputs=[FieldDef(key="collected", type=FieldType.list)],
        entry_point="loop",
        nodes=[
            Node(
                key="loop",
                type="loop",
                config={"body": ["inner"], "items": ["first", "second"], "parallel": parallel, "max_concurrency": 2},
            ),
            Node(
                key="inner",
                type="subworkflow",
                config={
                    "workflow_id": "leaf",
                    "version": 3,
                    "timeout": 3,
                    "inputs_mapping": {
                        "marker": {"ref": ["input", "marker"]},
                        "index": {"ref": ["sys", "iteration_index"]},
                    },
                },
                outputs=[field],
            ),
        ],
        edges=[Edge(source="loop", target="END")],
    )
    bind_result(leaf, source="emit", bindings={"value": {"ref": ["nodes", "emit", "outputs", "value"]}})
    bind_result(child, source="loop", bindings={"collected": {"ref": ["nodes", "loop", "outputs", "collected"]}})
    leaf.nodes.insert(
        0,
        Node(
            key="llm",
            type="llm",
            inputs={"user_prompt": "index=${input.index}"},
            config={"provider_ref": "offline/model", "max_retries": 0},
        ),
    )
    leaf.entry_point = "llm"
    leaf.edges.insert(0, Edge(source="llm", target="emit"))
    selected = Node(
        key="selected",
        type="subworkflow",
        config={"workflow_id": "child", "version": 2, "inputs_mapping": {"marker": "sample"}},
        outputs=child.outputs,
    )
    definition = _definition(selected, body=True)
    deps = NodeDeps(recorder=recorder, callbacks=[offline_sdk.handler], chat_model_factory=lambda *_: OfflineChat())
    registry = WorkflowRegistry(deps=deps, recorder=recorder)
    # Deliberate incompatible current fact proves scope cannot fall back to it.
    unrelated = leaf.model_copy(deep=True, update={"workflow_id": "child", "version": 9})
    registry.register_uncompiled(unrelated)
    before_definitions = deepcopy(registry._definitions)
    versions = {("draft", 1): definition, ("child", 2): child, ("leaf", 3): leaf}
    with ThreadPoolExecutor(max_workers=1) as worker:
        result = worker.submit(
            _invoke_target,
            definition,
            "selected",
            deps,
            registry=registry,
            versions=versions,
            index=0,
            item="root-only",
            timeout=10,
        ).result(20)
    assert result["nodes__selected__outputs"] == {
        "collected": [
            {"iteration_index": 0, "outputs": {"inner": {"value": "sample0"}}},
            {"iteration_index": 1, "outputs": {"inner": {"value": "sample1"}}},
        ]
    }
    assert registry._definitions == before_definitions
    assert not registry.has_workflow("leaf")
    assert len(recorder.started) == 3 and all(ctx.mode == "single_node" for ctx in recorder.started)
    child_ctx = next(ctx for ctx in recorder.started if ctx.workflow_id == "child")
    assert (
        child_ctx.workflow_version == 2 and child_ctx.parent_run_id == "a" and child_ctx.parent_node_key == "selected"
    )
    assert child_ctx.input_data == {"marker": "sample"}
    leaves = [ctx for ctx in recorder.started if ctx.workflow_id == "leaf"]
    assert len(leaves) == 2 and {ctx.input_data["index"] for ctx in leaves} == {0, 1}
    assert all(
        ctx.workflow_version == 3
        and ctx.parent_run_id == child_ctx.run_id
        and ctx.parent_node_key == "inner"
        and ctx.root_run_id == "a"
        and ctx.trace_id == "a" * 32
        for ctx in leaves
    )
    root_end = next(row for row in recorder.ends if row[1] == "selected")
    assert root_end[4].sub_run_id == child_ctx.run_id and root_end[4].iteration_index == 0
    inner_ends = [row for row in recorder.ends if row[1] == "inner"]
    assert {row[4].iteration_index for row in inner_ends} == {0, 1}
    assert {row[4].sub_run_id for row in inner_ends} == {ctx.run_id for ctx in leaves}
    assert len({row[4].execution_id for row in recorder.ends}) == len(recorder.ends)
    assert all(row[4].iteration_index is None for row in recorder.ends if row[1] == "emit")
    assert all(
        stack == ("draft", "child", "leaf") for ctx, stack, _, _, _ in recorder.contexts if ctx.workflow_id == "leaf"
    )
    assert all(
        deadline == (13.0 if ctx.workflow_id == "leaf" else 20.0) for ctx, _, _, deadline, _ in recorder.contexts
    )
    assert all(result.status == "success" for result in recorder.finished)
    offline_sdk.provider.force_flush()
    spans = {f"{span.context.span_id:016x}": span for span in offline_sdk.exporter.get_finished_spans()}
    llm_ends = [row for row in recorder.ends if row[1] == "llm"]
    assert len(llm_ends) == 2
    for run_id, _, _, error, meta in llm_ends:
        leaf_ctx = next(ctx for ctx in leaves if ctx.run_id == run_id)
        index = leaf_ctx.input_data["index"]
        assert error is None and meta.span_id in spans
        span = spans[meta.span_id]
        assert f"{span.context.trace_id:032x}" == "a" * 32
        assert meta.tokens == {"in": 2 + index, "out": 3 + index, "total": 5 + 2 * index}
        ancestry = []
        while span.parent and f"{span.parent.span_id:016x}" in spans:
            span = spans[f"{span.parent.span_id:016x}"]
            ancestry.append(span.name)
        assert "selected" in ancestry and "inner" in ancestry and "workflow_run" in ancestry
    Console().print_json(
        data={
            "parallel": parallel,
            "child_version": child_ctx.workflow_version,
            "parent_node_key": child_ctx.parent_node_key,
            "root_run_id": child_ctx.root_run_id,
            "runs": len(recorder.started) + 1,
            "node_activations": len(recorder.ends),
            "all_contexts_restored": True,
        }
    )


def test_soft_deadline_waits_for_actual_synchronous_return(offline_sdk: SDK, monkeypatch: pytest.MonkeyPatch) -> None:
    """A crossed deadline must neither kill a synchronous call nor publish it."""
    entered, release = Event(), Event()
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    recorder = Capture()
    deps = NodeDeps(
        recorder=recorder,
        callbacks=[offline_sdk.handler],
        chat_model_factory=lambda *_: OfflineChat(entered=entered, release=release),
    )
    node = Node(
        key="llm",
        type="llm",
        inputs={"user_prompt": "index=0"},
        config={"provider_ref": "offline/model", "max_retries": 0},
    )
    with ThreadPoolExecutor(max_workers=1) as workers:
        future = workers.submit(_invoke_target, _definition(node), "llm", deps, timeout=5)
        try:
            assert entered.wait(10)
            clock[0] = 15.0
            assert not future.done() and recorder.ends == []
        finally:
            release.set()
        with pytest.raises(Exception, match="deadline exceeded"):
            future.result(15)
    assert len(recorder.ends) == 1 and recorder.ends[0][2]["response"] == "index=0"
    assert "deadline exceeded" in recorder.ends[0][3]


def test_nonzero_body_cursor_keeps_literal_sample(offline_sdk: SDK) -> None:
    """Default-only cursor metadata or double evaluation of samples fails."""
    recorder = Capture()
    node = Node(
        key="selected",
        type="python",
        inputs={"index": {"ref": ["sys", "iteration_index"]}, "item": {"ref": ["sys", "iteration_item"]}},
        outputs=[FieldDef(key="index", type=FieldType.int), FieldDef(key="item", type=FieldType.json)],
        config={"code": "def main(index, item):\n    return {'index': index, 'item': item}", "sandboxed": False},
    )
    deps = NodeDeps(recorder=recorder)
    literal = {"ref": ["input", "untouched"], "text": "${input.untouched}"}
    with ThreadPoolExecutor(max_workers=1) as workers:
        output = workers.submit(
            _invoke_target, _definition(node, body=True), "selected", deps, index=4, item=literal
        ).result(15)
    assert output["nodes__selected__outputs"] == {"index": 4, "item": literal}
    assert recorder.ends[0][4].iteration_index == 4
    output["nodes__selected__outputs"]["item"]["text"] = "changed"
    assert literal["text"] == "${input.untouched}"


def test_installed_sdk_versions() -> None:
    """Record actual installed versions, never reuse historical index versions."""
    names = [
        "langgraph",
        "langchain",
        "langchain-core",
        "langchain-openai",
        "langfuse",
        "opentelemetry-sdk",
        "pydantic",
        "tenacity",
        "httpx",
    ]
    versions = {name: version(name) for name in names}
    assert versions == {
        "langgraph": "1.2.11",
        "langchain": "1.3.15",
        "langchain-core": "1.5.4",
        "langchain-openai": "1.0.2",
        "langfuse": "3.9.1",
        "opentelemetry-sdk": "1.34.1",
        "pydantic": "2.11.1",
        "tenacity": "9.1.2",
        "httpx": "0.28.1",
    }, "dependency upgrade requires re-characterizing this EXP recipe"
    Console().print_json(data={"installed_versions": versions})
