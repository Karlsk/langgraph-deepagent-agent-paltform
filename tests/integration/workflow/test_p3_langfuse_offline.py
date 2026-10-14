"""Genuine SDK exporter, fake chat model and guarded PostgreSQL audit equality."""

import asyncio
import json
import re
import socket

import tenacity
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from typing import Any

import langfuse._client.span_processor as span_processor
import opentelemetry.trace as otel_trace
import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from langgraph.checkpoint.memory import MemorySaver
from langfuse import Langfuse
from langfuse._client.resource_manager import LangfuseResourceManager
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import PrivateAttr
from rich.console import Console
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.core import observability
from app.core.config import settings
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.agents import workflow_bridge
from app.services.agents.chatflow_graph import build_chatflow_graph
from app.services.agents.runtime import WorkflowAppRuntime
from app.services.agents.workflow_bridge import _execute_current_workflow
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow._audit import _LLM_INVOCATION, _NODE_META, _RUN_CONTEXT
from app.workflow.dsl import Edge, FieldDef, FieldType, Node
from app.workflow.ports import NodeDeps, RunContext
from app.workflow.registry import WorkflowRegistry
from app.workflow.store import _publish_definition_committed, delete_definition_yaml, load_definition, save_definition
from tests.unit.agents.test_workflow_runtime import _make_app
from tests.unit.workflow.test_graph_builder import make_definition

pytestmark = pytest.mark.integration


class RetryableFailure(RuntimeError):
    """Fake provider failure exercised through the real retry and SDK paths."""

    status_code = 503


class FakeChat(BaseChatModel):
    """No provider transport; return distinguishable model input and real usage."""

    barrier: Any = None
    failures: int = 0
    _calls: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "offline-p3"

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        assert "password=canary" in messages[-1].content
        if self.barrier is not None:
            self.barrier.wait(timeout=10)
        self._calls += 1
        if self._calls <= self.failures:
            raise RetryableFailure("offline retry")
        marker = re.search(r"item=(\d+)", messages[-1].content)
        index = int(marker[1]) if marker else 0
        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(
                        content="ok",
                        usage_metadata={
                            "input_tokens": 2 + index,
                            "output_tokens": 3 + index,
                            "total_tokens": 5 + 2 * index,
                        },
                    )
                )
            ]
        )


@pytest.fixture()
def offline_sdk(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[InMemorySpanExporter, TracerProvider]]:
    """Isolate SDK resources and OTel, denying all Python socket connections."""

    def denied(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("network forbidden in offline SDK acceptance")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setenv("LANGFUSE_TRACING_ENABLED", "true")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-p3-offline")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-p3-offline")
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("LANGFUSE_FLUSH_INTERVAL", "0.1")
    monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", True)
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "LANGFUSE_PUBLIC_KEY", "pk-p3-offline")
    monkeypatch.setattr(settings, "LANGFUSE_SECRET_KEY", "sk-p3-offline")
    monkeypatch.setattr(settings, "LANGFUSE_HOST", "http://127.0.0.1:9")
    monkeypatch.setattr(LangfuseResourceManager, "_instances", {})
    provider = TracerProvider()
    monkeypatch.setattr(otel_trace, "_TRACER_PROVIDER", provider)
    exporter = InMemorySpanExporter()
    monkeypatch.setattr(span_processor, "OTLPSpanExporter", lambda **_: exporter)
    monkeypatch.setattr(Langfuse, "auth_check", lambda _: True)
    observability.langfuse_init()
    try:
        yield exporter, provider
    finally:
        provider.force_flush()
        for resource in list(LangfuseResourceManager._instances.values()):
            resource.shutdown()
        provider.shutdown()


def _registry(engine: Engine, callback: Any, *, barrier: Any = None, failures: int = 0) -> WorkflowRegistry:
    return WorkflowRegistry(
        deps=NodeDeps(
            chat_model_factory=lambda *_: FakeChat(barrier=barrier, failures=failures),
            callbacks=[callback, callback] if callback else None,
        ),
        recorder=DbRunRecorder(lambda: Session(engine)),
    )


def _save_tree(engine: Engine, *, parallel: bool = False) -> None:
    child = make_definition(
        workflow_id="child",
        entry_point="llm",
        nodes=[
            Node(
                key="llm",
                type="llm",
                config={"provider_ref": "fake/model", "max_retries": 1},
                inputs={"user_prompt": "password=canary " + "x" * 1000},
            )
        ],
        edges=[Edge(source="llm", target="END")],
        outputs=[FieldDef(key="response", type=FieldType.str)],
        result_bindings={"llm": {"response": {"ref": ["nodes", "llm", "outputs", "response"]}}},
    )
    if parallel:
        child.nodes[0].inputs["user_prompt"] = "password=canary item=${sys.iteration_index} " + "x" * 1000
        child.entry_point = "loop"
        child.nodes.insert(
            0, Node(key="loop", type="loop", config={"body": ["llm"], "items": [0, 1], "parallel": True})
        )
        child.nodes[-1].inputs = {"collected": {"ref": ["nodes", "loop", "outputs", "collected"]}}
        child.nodes[-1].outputs = [FieldDef(key="collected", type=FieldType.list)]
        child.edges = [Edge(source="loop", target="formal_result_0"), Edge(source="formal_result_0", target="END")]
        child.outputs = [FieldDef(key="collected", type=FieldType.list)]
    parent = make_definition(
        workflow_id="parent",
        entry_point="sub",
        nodes=[
            Node(
                key="sub",
                type="subworkflow",
                config={"workflow_id": "child", "version": 1, "inputs_mapping": {}},
                outputs=[FieldDef(key="response", type=FieldType.str)],
            )
        ],
        edges=[Edge(source="sub", target="END")],
        outputs=[FieldDef(key="response", type=FieldType.str)],
        result_bindings={"sub": {"response": {"ref": ["nodes", "sub", "outputs", "response"]}}},
    )
    if parallel:
        parent.nodes[0].outputs = child.outputs
        parent.outputs = child.outputs
        parent.nodes[-1].inputs = {"collected": {"ref": ["nodes", "sub", "outputs", "collected"]}}
        parent.nodes[-1].outputs = child.outputs
    with Session(engine) as session:
        save_definition(child, session=session)
        save_definition(parent, session=session)


@pytest.mark.parametrize("parallel", [False, True])
def test_concurrent_nested_sdk_ids_match_persisted_rows(
    pg_engine: Engine,
    mirror_dir: Any,
    offline_sdk: tuple[InMemorySpanExporter, TracerProvider],
    parallel: bool,
) -> None:
    """Lost root context, callback duplication and child-parent detachment fail here."""
    exporter, provider = offline_sdk
    handler = observability.get_langfuse_callback_handler()
    count = 4 if parallel else 2
    registry = _registry(pg_engine, handler, barrier=Barrier(count))
    _save_tree(pg_engine, parallel=parallel)

    def run(label: str) -> Any:
        with Session(pg_engine) as session:
            result = _execute_current_workflow(
                session,
                registry,
                "parent",
                {},
                run_ctx=RunContext(
                    run_id=label,
                    workflow_id="parent",
                    trace_id=label * 32,
                ),
            )
        assert _RUN_CONTEXT.get() is None and _NODE_META.get() is None and _LLM_INVOCATION.get() is None
        return result

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, ["a", "b"]))
    assert all(result.status == "success" for result in results)
    provider.force_flush()
    spans = {f"{span.context.span_id:016x}": span for span in exporter.get_finished_spans()}
    evidence = []
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_type == "llm")).all()
        assert len(runs) == 4 and len(nodes) == count
        for node in nodes:
            run_row = next(row for row in runs if row.run_id == node.run_id)
            assert node.span_id in spans
            span = spans[node.span_id]
            assert f"{span.context.trace_id:032x}" == run_row.trace_id == run_row.root_run_id * 32
            marker = re.search(r"item=(\d+)", node.inputs["user_prompt"])
            index = int(marker[1]) if marker else 0
            assert node.tokens == {"in": 2 + index, "out": 3 + index, "total": 5 + 2 * index}
            exported_input = json.loads(span.attributes["langfuse.observation.input"])
            assert exported_input[-1]["content"] == node.inputs["user_prompt"]
            assert len(exported_input[-1]["content"]) < 600
            ancestry = []
            current = span
            while current.parent and f"{current.parent.span_id:016x}" in spans:
                current = spans[f"{current.parent.span_id:016x}"]
                ancestry.append(current.name)
            assert "sub" in ancestry and "workflow_run" in ancestry
            usage = json.loads(span.attributes["langfuse.observation.usage_details"])
            assert usage == {"input": 2 + index, "output": 3 + index, "total": 5 + 2 * index}
            evidence.append(
                {
                    "run_id": node.run_id,
                    "trace_id": run_row.trace_id,
                    "span_id": node.span_id,
                    "tokens": node.tokens,
                    "exported_usage": usage,
                }
            )
            assert "canary" not in json.dumps(node.inputs)
            assert len(node.inputs["user_prompt"]) < 600
            assert span.parent is not None and f"{span.parent.span_id:016x}" in spans
        assert len({node.span_id for node in nodes}) == count
    generations = [span for span in spans.values() if span.attributes.get("langfuse.observation.type") == "generation"]
    assert len(generations) == count
    Console().print_json(data={"parallel_send": parallel, "persisted_equals_sdk": evidence})
    assert "canary" not in str([dict(span.attributes) for span in spans.values()])


@pytest.mark.parametrize("explicit_trace", [False, True])
def test_upstream_sdk_parent_is_preserved(
    pg_engine: Engine,
    mirror_dir: Any,
    offline_sdk: tuple[InMemorySpanExporter, TracerProvider],
    explicit_trace: bool,
) -> None:
    """An existing chat parent remains ancestor unless the caller pins another trace."""
    exporter, provider = offline_sdk
    handler = observability.get_langfuse_callback_handler()
    registry = _registry(pg_engine, handler)
    _save_tree(pg_engine)
    with Session(pg_engine) as session:
        result = RunnableLambda(
            lambda _: _execute_current_workflow(
                session,
                registry,
                "parent",
                {},
                run_ctx=RunContext(
                    run_id="upstream-test", workflow_id="parent", trace_id="c" * 32 if explicit_trace else ""
                ),
            )
        ).invoke({}, config={"callbacks": [handler], "run_name": "upstream-chat"})
    assert result.status == "success"
    provider.force_flush()
    spans = {span.context.span_id: span for span in exporter.get_finished_spans()}
    upstream = next(span for span in spans.values() if span.name == "upstream-chat")
    with Session(pg_engine) as session:
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
        assert root.trace_id == ("c" * 32 if explicit_trace else f"{upstream.context.trace_id:032x}")
        child_node = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_type == "llm")).one()
        assert child_node.span_id is not None
    generation = next(
        span for span in spans.values() if span.attributes.get("langfuse.observation.type") == "generation"
    )
    ancestors = []
    current = generation
    while current.parent and current.parent.span_id in spans:
        ancestors.append(current.parent.span_id)
        current = spans[current.parent.span_id]
    assert (upstream.context.span_id in ancestors) is (not explicit_trace)
    assert f"{generation.context.trace_id:032x}" == root.trace_id


@pytest.mark.parametrize("mode", ["disabled", "export_error", "export_delay", "sdk_changed", "sdk_enter_error"])
def test_observability_failures_do_not_change_business_result(
    pg_engine: Engine,
    mirror_dir: Any,
    offline_sdk: tuple[InMemorySpanExporter, TracerProvider],
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    """A failing/delayed exporter or incompatible SDK cannot fail the run."""
    exporter, provider = offline_sdk
    handler = observability.get_langfuse_callback_handler()
    registry = _registry(pg_engine, handler)
    _save_tree(pg_engine)
    entered = Event()
    release = Event()

    def export(spans: Any) -> Any:
        entered.set()
        if mode == "export_delay":
            assert release.wait(timeout=15)
            return SpanExportResult.SUCCESS
        raise RuntimeError("offline exporter unavailable")

    if mode.startswith("export_"):
        monkeypatch.setattr(exporter, "export", export)
    elif mode == "disabled":
        monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", False)
        registry = _registry(pg_engine, None)
    elif mode == "sdk_changed":

        class ChangedRuns(dict):
            """SDK internal value shape changed while its callback still works."""

            def get(self, key: Any, default: Any = None) -> Any:
                return object()

        handler.runs = ChangedRuns()
    elif mode == "sdk_enter_error":

        def broken(**kwargs: Any) -> Any:
            raise RuntimeError("offline observation failure")

        monkeypatch.setattr(Langfuse, "start_as_current_observation", lambda *_, **kw: broken(**kw))

    try:
        with Session(pg_engine) as session:
            result = _execute_current_workflow(session, registry, "parent", {})
        assert result.status == "success" and result.output == {"response": "ok"}
        if mode.startswith("export_"):
            assert entered.wait(timeout=5)
        assert _RUN_CONTEXT.get() is None and _NODE_META.get() is None
        with Session(pg_engine) as session:
            node = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_type == "llm")).one()
            assert node.tokens == {"in": 2, "out": 3, "total": 5}
            if mode in {"disabled", "sdk_changed", "sdk_enter_error"}:
                assert node.span_id is None
    finally:
        release.set()
        provider.force_flush()
    if mode == "disabled":
        assert exporter.get_finished_spans() == ()


@pytest.mark.parametrize("failures", [1, 2])
def test_retry_and_failure_keep_final_span_and_reset_context(
    pg_engine: Engine,
    mirror_dir: Any,
    offline_sdk: tuple[InMemorySpanExporter, TracerProvider],
    monkeypatch: pytest.MonkeyPatch,
    failures: int,
) -> None:
    """Final-attempt metadata cannot retain an earlier attempt or previous run."""
    exporter, provider = offline_sdk
    monkeypatch.setattr(tenacity.nap, "sleep", lambda _: None)
    handler = observability.get_langfuse_callback_handler()
    registry = _registry(pg_engine, handler, failures=failures)
    _save_tree(pg_engine)
    with Session(pg_engine) as session:
        result = _execute_current_workflow(session, registry, "parent", {})
    assert result.status == ("success" if failures == 1 else "failed")
    assert _LLM_INVOCATION.get() is None and _NODE_META.get() is None and _RUN_CONTEXT.get() is None
    with Session(pg_engine) as session:
        node = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_type == "llm")).one()
        assert node.attempt == 2
        assert node.tokens == ({"in": 2, "out": 3, "total": 5} if failures == 1 else None)
        old_span_id = node.span_id
        old_run = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == node.run_id)).one()
    provider.force_flush()
    generations = [
        span
        for span in exporter.get_finished_spans()
        if span.attributes.get("langfuse.observation.type") == "generation"
    ]
    assert len(generations) == 2
    last = max(generations, key=lambda span: span.start_time)
    assert f"{last.context.span_id:016x}" == old_span_id
    assert f"{last.context.trace_id:032x}" == old_run.trace_id
    succeeding_registry = _registry(pg_engine, handler)
    with Session(pg_engine) as session:
        next_result = _execute_current_workflow(session, succeeding_registry, "parent", {})
        assert next_result.status == "success"
        child = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == next_result.run_id)).one()
        node = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == child.run_id, WorkflowNodeRunAsset.node_type == "llm"
            )
        ).one()
        assert node.attempt == 1 and node.span_id != old_span_id
        assert child.trace_id != old_run.trace_id
        assert node.tokens == {"in": 2, "out": 3, "total": 5}


@pytest.mark.parametrize("stream", [False, True])
def test_actual_async_chatgraph_retains_sdk_ancestor_through_threadpool(
    pg_engine: Engine,
    mirror_dir: Any,
    offline_sdk: tuple[InMemorySpanExporter, TracerProvider],
    monkeypatch: pytest.MonkeyPatch,
    stream: bool,
) -> None:
    """Actual chat entry, worker bridge, child SDK and DB agree on ownership/trace."""
    exporter, provider = offline_sdk
    handler = observability.get_langfuse_callback_handler()
    _save_tree(pg_engine)
    with Session(pg_engine) as session:
        parent = load_definition(session, "parent")
        parent.kind = "chat"
        parent.nodes = [parent.nodes[0]]
        answer = FieldDef(key="answer", type=FieldType.str)
        parent.outputs = [answer]
        parent.nodes.append(
            Node(
                key="reply",
                type="python",
                outputs=[answer],
                inputs={"response": {"ref": ["nodes", "sub", "outputs", "response"]}},
                config={"sandboxed": False, "code": "def main(response):\n    return {'answer': response}"},
            )
        )
        parent.edges = [Edge(source="sub", target="reply"), Edge(source="reply", target="END")]
        published_child = _publish_definition_committed(session, "child", None)
        parent.nodes[0].config["version"] = published_child.version
        # kind is immutable once stored: drop the current row and rebuild under the same id.
        delete_definition_yaml("parent", session=session)
        save_definition(parent, session=session)
        published_root = _publish_definition_committed(session, "parent", None)
    monkeypatch.setattr(workflow_bridge.database_service, "engine", pg_engine)
    workflow_bridge.set_workflow_registry(_registry(pg_engine, handler))
    saver = MemorySaver()
    graph = build_chatflow_graph("parent", saver, workflow_version=published_root.version)
    runtime = WorkflowAppRuntime(
        app_cfg=_make_app(workflow_id="parent", workflow_version=published_root.version),
        graph=graph,
        checkpointer=saver,
    )
    config = runtime._build_config("offline-chat-session", "17", "ada")
    config["callbacks"] = [handler]
    config["run_name"] = "actual-upstream-chat"

    async def turn() -> None:
        payload = {"messages": [HumanMessage(content="hello")]}
        if stream:
            chunks = [chunk async for chunk in runtime._stream(payload, config)]
            assert len(chunks) == 1 and "ok" in chunks[0].content
        else:
            output = await runtime._run(payload, config)
            assert "ok" in str(output)
        assert _RUN_CONTEXT.get() is None and _NODE_META.get() is None and _LLM_INVOCATION.get() is None

    try:
        asyncio.run(turn())
    finally:
        workflow_bridge.reset_workflow_registry()
    provider.force_flush()
    spans = {span.context.span_id: span for span in exporter.get_finished_spans()}
    upstream = next(span for span in spans.values() if span.name == "actual-upstream-chat")
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
    assert len(runs) == 2
    root = next(run for run in runs if run.parent_run_id is None)
    child = next(run for run in runs if run.parent_run_id is not None)
    assert root.kind == "chat" and root.trigger == "chat" and root.mode == "release"
    assert root.input_data == {"query": "hello"}
    assert root.workflow_version == published_root.version and child.workflow_version == published_child.version
    assert root.created_by == child.created_by == "ada"
    assert root.session_id == child.session_id == "offline-chat-session"
    assert child.parent_run_id == child.root_run_id == root.root_run_id == root.run_id
    assert root.trace_id == child.trace_id == f"{upstream.context.trace_id:032x}"
    node = next(node for node in nodes if node.node_type == "llm")
    assert node.run_id == child.run_id and node.span_id is not None
    generation = spans[int(node.span_id, 16)]
    assert f"{generation.context.trace_id:032x}" == child.trace_id
    assert node.tokens == {"in": 2, "out": 3, "total": 5}
    assert json.loads(generation.attributes["langfuse.observation.usage_details"]) == {
        "input": 2,
        "output": 3,
        "total": 5,
    }
    ancestors = []
    current = generation
    while current.parent and current.parent.span_id in spans:
        current = spans[current.parent.span_id]
        ancestors.append(current.name)
    assert "actual-upstream-chat" in ancestors and "chatflow" in ancestors and "sub" in ancestors
