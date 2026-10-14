"""Formal single-node execution, with pure preparation before every run."""

from dataclasses import replace
from typing import Any

import pytest
from pydantic import BaseModel
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.tools import StructuredTool
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.runnables.config import ensure_config, var_child_runnable_config
from tests.unit.workflow.test_p6_debug_exploration import _bind
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.workflow.dsl import FieldDef, FieldType, Node, Edge, WorkflowDefinition, SecretRef, MemoryConfig
from app.workflow import rules
from app.workflow.nodes.http_node import HTTPNode
from app.workflow.var_pool import VarPool
import app.workflow.registry as registry_module
from tests.unit.workflow.test_registry_recorder import Recorder
from app.workflow.validation import WorkflowMeta
from tests.unit.workflow.p6_debug_fixtures import debug_definition, debug_body, debug_python
from tests.unit.workflow.p4_fixtures import bind_result, caller
from tests.unit.workflow.nodes.test_react_node import patch_agent, make_deps

from app.schemas.workflow_debug import DebugExecuteRequest, DebugLimits, DebugContext
from app.services.workflow.node_admission import _enforce_python_node_policy
from app.services.workflow.node_debug import (
    NodeDebugExecution,
    PreparedNodeDebug,
    _debug_definition_hash,
    _execute_node_debug,
    _prepare_node_debug_execution,
)
from app.workflow.ports import NodeDeps
from app.services.workflow.memory_run_recorder import MemoryRunRecorder
from app.workflow.registry import _RUN_STACK
from app.workflow.validation import ValidationContext, _analyze_debug_target
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.unit


@pytest.fixture
def prepared_python_execution() -> NodeDebugExecution:
    """Prepared python execution."""
    definition = leaf("debug")
    _enforce_python_node_policy(definition.nodes[0])
    target, report = _analyze_debug_target(definition, node_key="emit", ctx=ValidationContext(), allow_pin=False)
    assert report.ok and target is not None
    prepared = PreparedNodeDebug(
        target,
        {},
        _debug_definition_hash(target.definition),
        DebugLimits(
            timeout_seconds=600, request_bytes=2097152, process_nodes=1000, process_bytes=2097152, result_bytes=2097152
        ),
    )
    execution, report = _prepare_node_debug_execution(
        prepared,
        DebugExecuteRequest(definition=target.definition, definition_hash=prepared.definition_hash),
        secrets_env={},
        created_by="tester",
    )
    assert report.ok and execution is not None
    return execution


def test_real_python_single_node(prepared_python_execution: NodeDebugExecution) -> None:
    """Real python single node."""
    result = _execute_node_debug(prepared_python_execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success"
    assert result.outputs == {"value": "v1"}
    assert result.run_id == prepared_python_execution.run_ctx.run_id
    assert result.node_key == "emit"
    assert len(result.nodes) == 1


def prepare(
    definition: WorkflowDefinition,
    *,
    key: str | None = None,
    selected: dict[tuple[str, int], WorkflowDefinition] | None = None,
    bindings: list | None = None,
    context: dict | None = None,
    timeout: int = 600,
) -> NodeDebugExecution:
    """Prepare."""
    facts = selected or {}
    for item in [definition, *facts.values()]:
        for node in item.nodes:
            if node.type == "python":
                _enforce_python_node_policy(node)
    ctx = ValidationContext(
        known_workflows={
            wid: WorkflowMeta(workflow_id=wid, kind=d.kind, versions=[v]) for (wid, v), d in facts.items()
        },
        workflow_versions={wid: {v: d for (name, v), d in facts.items() if name == wid} for wid, _ in facts},
    )
    target, report = _analyze_debug_target(
        definition, node_key=key or definition.entry_point, ctx=ctx, allow_pin=False
    )
    assert report.ok and target is not None, report
    prepared = PreparedNodeDebug(
        target,
        facts,
        _debug_definition_hash(target.definition),
        DebugLimits(
            timeout_seconds=timeout,
            request_bytes=2097152,
            process_nodes=1000,
            process_bytes=2097152,
            result_bytes=2097152,
        ),
    )
    execution, report = _prepare_node_debug_execution(
        prepared,
        DebugExecuteRequest(
            definition=target.definition,
            definition_hash=prepared.definition_hash,
            bindings=bindings or [],
            context=context or {},
        ),
        secrets_env={},
        created_by="tester",
    )
    assert report.ok and execution is not None, report
    return execution


@pytest.mark.parametrize("mode", ["foreach", "while"])
@pytest.mark.parametrize("index", [0, 7])
def test_body_index_matches_actual_metadata(mode: str, index: int) -> None:
    """Body index matches actual metadata."""
    definition = debug_body({"ref": ["sys", "iteration_index"]}, mode=mode)
    execution = prepare(definition, key="emit", context={"iteration_index": index})
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success" and result.outputs == {"value": index}
    assert [(n.node_key, n.iteration_index) for n in result.nodes] == [("emit", index)]


def test_literal_binding_and_root_neighbors_do_not_run() -> None:
    """Literal binding and root neighbors do not run."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes.insert(0, debug_python("before"))
    definition.nodes.append(debug_python("after"))
    definition.entry_point = "before"
    definition.edges = [Edge(source="before", target="emit"), Edge(source="emit", target="after")]
    literal = {"ref": ["sys", "run_id"], "text": "${secrets.unresolved}"}
    execution = prepare(
        definition, key="emit", bindings=[{"path": ["nodes", "before", "outputs", "value"], "value": literal}]
    )
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.outputs == {"value": literal}
    assert [n.node_key for n in result.nodes] == ["emit"]


@pytest.mark.parametrize("kind", ["llm", "http", "react"])
def test_formal_other_types(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Formal other types."""
    if kind == "http":
        node = Node(
            key="target",
            type=kind,
            inputs={"url": "https://example.invalid"},
            config={"mock_enabled": True, "mock_responses": {"https://example.invalid": '{"ok": true}'}},
        )
        deps = NodeDeps()
    else:
        node = Node(
            key="target",
            type=kind,
            config={"provider_ref": "offline/model"},
            inputs={"user_prompt": "hello", **({"tools": ["search"]} if kind == "react" else {})},
        )
        deps = NodeDeps(chat_model_factory=lambda *args: FakeListChatModel(responses=["answer"]))
        if kind == "react":
            patch_agent(monkeypatch)
            deps, _ = make_deps()
    definition = WorkflowDefinition(workflow_id="draft", entry_point="target", nodes=[node])
    result = _execute_node_debug(prepare(definition), deps=deps, max_nesting_depth=3)
    assert result.status == "success", result.error
    assert len(result.nodes) == 1 and result.nodes[0].node_type == kind
    assert result.outputs is not None


def test_real_compiled_nested_tasks() -> None:
    """Real compiled nested tasks."""
    grandchild = leaf("grandchild", version=3)
    child = caller("child", child_id="grandchild", pin=3, version=2)
    root = caller("draft", pin=2)
    result = _execute_node_debug(
        prepare(root, selected={("child", 2): child, ("grandchild", 3): grandchild}),
        deps=NodeDeps(),
        max_nesting_depth=3,
    )
    assert result.status == "success" and result.outputs == {"value": "v1"}
    assert [(r.workflow_id, r.base_version) for r in result.runs] == [("draft", 1), ("child", 2), ("grandchild", 3)]
    assert all(r.root_run_id == result.run_id for r in result.runs)
    assert result.runs[1].parent_run_id == result.run_id
    assert result.nodes[0].sub_run_id == result.runs[1].run_id


def test_real_output_mismatch_retains_diagnostic(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real output mismatch retains diagnostic."""
    definition = leaf("debug")
    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", lambda *a, **kw: {"value": 42})
    result = _execute_node_debug(prepare(definition), deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "failed" and result.failure_reason == "EXECUTION_FAILED"
    assert result.outputs is None and result.diagnostic_outputs == {"value": 42}


@pytest.mark.parametrize("child_timeout", [False, True])
def test_factual_deadline_and_no_later_child_node(monkeypatch: pytest.MonkeyPatch, child_timeout: bool) -> None:
    """Factual deadline and no later child node."""
    clock = [10.0]
    calls = []
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])

    def late(*args: Any, **kwargs: Any) -> dict:
        calls.append(True)
        clock[0] += 3
        return {"value": "v1"}

    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", late)
    definition = leaf("draft")
    facts = {}
    if child_timeout:
        child = leaf("child")
        child.nodes.append(debug_python("after"))
        child.edges = [Edge(source="emit", target="after"), Edge(source="after", target="END")]
        bind_result(child, source="after", bindings={"value": {"ref": ["nodes", "emit", "outputs", "value"]}})
        facts[("child", 1)] = child
        definition = caller("draft", timeout=2)
    execution = prepare(definition, selected=facts, timeout=600 if child_timeout else 2)
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "failed" and result.failure_reason == "TIMEOUT"
    assert len(calls) == 1


def test_timeout_words_are_not_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Timeout words are not timeout."""

    def fail(*a: Any, **kw: Any) -> dict:
        raise RuntimeError("subworkflow execution deadline exceeded TIMEOUT")

    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", fail)
    result = _execute_node_debug(prepare(leaf("draft")), deps=NodeDeps(), max_nesting_depth=3)
    assert result.failure_reason == "EXECUTION_FAILED"


def test_result_budget_and_process_budget_keep_real_terminal() -> None:
    """Result budget and process budget keep real terminal."""
    execution = prepare(leaf("draft"))
    execution = replace(
        execution,
        prepared=replace(
            execution.prepared,
            limits=execution.prepared.limits.model_copy(update={"process_bytes": 1, "result_bytes": 1}),
        ),
    )
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success" and result.outputs is None
    assert result.result_omitted and result.process_incomplete and result.nodes == []


def test_generated_identity_and_actual_expression_preflight() -> None:
    """Generated identity and actual expression preflight."""
    definition = debug_definition({"ref": ["sys", "run_id"]})
    execution = prepare(definition)
    assert execution.state["sys"]["run_id"] == execution.run_ctx.run_id
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.outputs == {"value": result.run_id}
    assert execution.run_ctx.definition_snapshot == ""


def test_actual_react_graph_with_fake_model_and_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Actual react graph with fake model and tool."""
    definition = WorkflowDefinition(
        workflow_id="draft",
        entry_point="agent",
        nodes=[
            Node(
                key="agent",
                type="react",
                config={"provider_ref": "offline/model", "max_iterations": 3},
                inputs={"user_prompt": "hello", "tools": ["search"]},
            )
        ],
    )
    calls: list[str] = []
    tool = StructuredTool.from_function(
        lambda query: calls.append(query) or "found",
        name="search",
        description="Offline search",
        args_schema=SearchArgs,
    )
    result = _execute_node_debug(
        prepare(definition),
        deps=NodeDeps(chat_model_factory=lambda *a: ToolChat(), tool_resolver=lambda *a: [tool]),
        max_nesting_depth=3,
    )
    assert result.status == "success", result.error
    assert result.outputs is not None and result.outputs["result"] == "final answer"
    assert calls == ["query"]
    assert len(result.nodes) == 1


class SearchArgs(BaseModel):
    query: str


class ToolChat(BaseChatModel):
    endless: bool = False
    seen: Any = None

    @property
    def _llm_type(self) -> str:
        return "offline-tools"

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        return self

    def _generate(self, messages: Any, stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        if self.seen is not None:
            self.seen.append(ensure_config())
        output = (
            AIMessage(content="final answer")
            if any(isinstance(m, ToolMessage) for m in messages) and not self.endless
            else AIMessage(content="", tool_calls=[{"name": "search", "args": {"query": "query"}, "id": "call"}])
        )
        return ChatResult(generations=[ChatGeneration(message=output)])


@pytest.mark.parametrize("mutation", ["hash", "definition", "missing", "context", "actual", "secret"])
def test_pure_prepare_rejects_before_run(mutation: str) -> None:
    """Pure prepare rejects before run."""
    definition = debug_definition({"ref": ["input", "value"]}, fields=[FieldDef(key="value")])
    execution = prepare(definition, bindings=[{"path": ["input", "value"], "value": "good"}])
    request = DebugExecuteRequest(
        definition=execution.prepared.target.definition.model_copy(deep=True),
        definition_hash=execution.prepared.definition_hash,
        bindings=[{"path": ["input", "value"], "value": "good"}],
    )
    prepared = execution.prepared
    if mutation == "hash":
        request.definition_hash = "0" * 64
    elif mutation == "definition":
        request.definition.name = "changed"
    elif mutation == "missing":
        request.bindings = []
    elif mutation == "context":
        request.context = DebugContext(history=[])
    elif mutation == "actual":
        # Static source is a legal list; the actual messages must still pass formal shape rules.
        definition = WorkflowDefinition(
            workflow_id="draft",
            entry_point="emit",
            inputs=[FieldDef(key="messages", type=FieldType.list)],
            nodes=[
                Node(
                    key="emit",
                    type="llm",
                    config={"provider_ref": "offline/model"},
                    inputs={"messages": {"ref": ["input", "messages"]}},
                )
            ],
        )
        target, report = _analyze_debug_target(definition, node_key="emit", ctx=ValidationContext(), allow_pin=False)
        assert report.ok and target is not None
        prepared = replace(prepared, target=target, definition_hash=_debug_definition_hash(target.definition))
        request = DebugExecuteRequest(
            definition=target.definition,
            definition_hash=prepared.definition_hash,
            bindings=[{"path": ["input", "messages"], "value": [{"role": "invalid", "content": "text"}]}],
        )
    elif mutation == "secret":
        definition = debug_definition({"ref": ["secrets", "needed"]})
        definition.secrets = {"needed": SecretRef(env="ABSENT_DEBUG_SECRET")}
        target, report = _analyze_debug_target(definition, node_key="emit", ctx=ValidationContext(), allow_pin=False)
        assert report.ok and target is not None
        prepared = replace(prepared, target=target, definition_hash=_debug_definition_hash(target.definition))
        request = DebugExecuteRequest(definition=target.definition, definition_hash=prepared.definition_hash)
    actual, report = _prepare_node_debug_execution(prepared, request, secrets_env={}, created_by="tester")
    assert actual is None and not report.ok


def test_resolves_only_required_secrets_and_keeps_literal_tools() -> None:
    """Resolves only required secrets and keeps literal tools."""
    definition = debug_definition({"ref": ["sys", "trace_id"]})
    definition.secrets = {"unused": SecretRef(env="ABSENT_DEBUG_SECRET")}
    execution = prepare(definition)
    assert execution.state["secrets"] == {}
    assert execution.state["_debug_resolved_inputs"]["value"] == execution.run_ctx.trace_id
    definition = WorkflowDefinition(
        workflow_id="draft",
        entry_point="agent",
        inputs=[FieldDef(key="tools", type=FieldType.list)],
        nodes=[
            Node(
                key="agent",
                type="react",
                config={"provider_ref": "offline/model"},
                inputs={"tools": {"ref": ["input", "tools"]}, "user_prompt": "hello"},
            )
        ],
    )
    execution = prepare(definition, bindings=[{"path": ["input", "tools"], "value": ["${literal}"]}])
    assert execution.state["_debug_resolved_inputs"]["tools"] == ["${literal}"]


@pytest.mark.parametrize("parallel", [False, True])
def test_compiled_child_loops_with_two_versions_and_no_parent_state(
    parallel: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Compiled child loops with two versions and no parent state."""
    leaves = [leaf("leaf", version=v, value=f"v{v}") for v in (1, 2)]
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        entry_point="loop",
        outputs=[FieldDef(key="collected", type=FieldType.list)],
        nodes=[
            Node(key="loop", type="loop", config={"items": [1, 2], "body": ["one", "two"], "parallel": parallel}),
            Node(key="one", type="subworkflow", config={"workflow_id": "leaf", "version": 1, "inputs_mapping": {}}),
            Node(key="two", type="subworkflow", config={"workflow_id": "leaf", "version": 2, "inputs_mapping": {}}),
        ],
        edges=[Edge(source="loop", target="END"), Edge(source="one", target="two")],
    )
    bind_result(child, source="loop", bindings={"collected": {"ref": ["nodes", "loop", "outputs", "collected"]}})
    root = debug_body({"ref": ["sys", "iteration_index"]})
    root.workflow_id = "draft"
    root.nodes[1] = Node(
        key="emit", type="subworkflow", config={"workflow_id": "child", "version": 2, "inputs_mapping": {}}
    )
    yaml_calls: list = []
    log_collectors: list = []
    original_yaml = registry_module.yaml.safe_dump

    def observe_yaml(*args: Any, **kwargs: Any) -> Any:
        yaml_calls.append(True)
        return original_yaml(*args, **kwargs)

    def unexpected_collector(*args: Any, **kwargs: Any) -> Any:
        log_collectors.append(True)
        raise AssertionError("debug must not retain legacy logs")

    monkeypatch.setattr(registry_module.yaml, "safe_dump", observe_yaml)
    monkeypatch.setattr(registry_module, "RunLogCollector", unexpected_collector)
    contexts: list = []
    original_start = MemoryRunRecorder.start_run

    def capture(self: Any, ctx: Any) -> None:
        contexts.append((ctx, _RUN_STACK.get()))
        original_start(self, ctx)

    monkeypatch.setattr(MemoryRunRecorder, "start_run", capture)
    finished: list = []
    original_finish = MemoryRunRecorder.finish_run

    def capture_finish(self: Any, run_id: str, result: Any) -> None:
        finished.append(result)
        original_finish(self, run_id, result)

    monkeypatch.setattr(MemoryRunRecorder, "finish_run", capture_finish)
    facts = {("child", 2): child, **{("leaf", d.version): d for d in leaves}}
    result = _execute_node_debug(
        prepare(root, key="emit", selected=facts, context={"iteration_index": 7}), deps=NodeDeps(), max_nesting_depth=3
    )
    assert result.status == "success", result.error
    assert result.outputs == {
        "collected": [
            {"iteration_index": i, "outputs": {"one": {"value": "v1"}, "two": {"value": "v2"}}} for i in (0, 1)
        ]
    }
    assert yaml_calls == [] and log_collectors == []
    assert all(ctx.definition_snapshot == "" for ctx, _ in contexts)
    assert all(ctx.input_data == {} for ctx, _ in contexts)
    assert all(run.execution_logs == [] for run in finished)
    assert all(stack == ("draft", "child", "leaf") for ctx, stack in contexts if ctx.workflow_id == "leaf")
    root_node = next(n for n in result.nodes if n.run_id == result.run_id)
    assert root_node.iteration_index == 7
    assert all(n.iteration_index is None for n in result.nodes if n.node_type == "python")
    assert len({n.execution_id for n in result.nodes}) == len(result.nodes)


def test_snapshot_failure_does_not_change_business_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Snapshot failure does not change business terminal."""

    def broken(self: Any) -> Any:
        raise RuntimeError("collector failed")

    monkeypatch.setattr(MemoryRunRecorder, "snapshot", broken)
    result = _execute_node_debug(prepare(leaf("draft")), deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success" and result.outputs == {"value": "v1"}
    assert result.process_incomplete and result.process_reasons == ["recorder_error"]


class ModelCalls(BaseCallbackHandler):
    def __init__(self) -> None:
        """Capture actual model callback invocations."""
        self.calls: list = []

    def on_chat_model_start(self, serialized: Any, messages: Any, **kwargs: Any) -> None:
        self.calls.append(kwargs)


@pytest.mark.parametrize("iterations", [1, 2, 3])
def test_real_react_budget_bounds_tool_calls_and_inherits_callbacks(iterations: int) -> None:
    """Actual prebuilt agent honors the existing superstep bound and callback tree."""
    seen: list = []
    tools_called: list = []
    callback = ModelCalls()
    tool = StructuredTool.from_function(
        lambda query: tools_called.append(query) or "found",
        name="search",
        description="Offline search",
        args_schema=SearchArgs,
    )
    definition = WorkflowDefinition(
        workflow_id="draft",
        entry_point="agent",
        nodes=[
            Node(
                key="agent",
                type="react",
                config={"provider_ref": "offline/model", "max_iterations": iterations},
                inputs={"user_prompt": "hello", "tools": ["search"]},
            )
        ],
    )
    with _bind(var_child_runnable_config, {"metadata": {"tag": "kept"}, "configurable": {"thread_id": "kept"}}):
        result = _execute_node_debug(
            prepare(definition),
            deps=NodeDeps(
                callbacks=[callback, callback],
                chat_model_factory=lambda *a: ToolChat(endless=True, seen=seen),
                tool_resolver=lambda *a: [tool],
            ),
            max_nesting_depth=3,
        )
    assert result.status == "success", result.error
    assert len(seen) == iterations and len(tools_called) == iterations - 1
    assert len(callback.calls) == iterations
    assert all(
        config["metadata"]["tag"] == "kept" and config["configurable"]["thread_id"] == "kept" for config in seen
    )
    assert result.outputs is not None and "more steps" in result.outputs["result"]


def test_dynamic_http_ssrf_uses_formal_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rendered loopback URL is denied before any actual HTTP transport call."""
    monkeypatch.setattr(
        "app.workflow.security.socket.getaddrinfo", lambda *a, **kw: [(2, 1, 6, "", ("127.0.0.1", 80))]
    )
    definition = WorkflowDefinition(
        workflow_id="draft",
        entry_point="fetch",
        inputs=[FieldDef(key="url")],
        nodes=[Node(key="fetch", type="http", inputs={"url": {"ref": ["input", "url"]}})],
    )
    definition.features.allow_private_networks = False
    result = _execute_node_debug(
        prepare(definition, bindings=[{"path": ["input", "url"], "value": "http://localhost/private"}]),
        deps=NodeDeps(),
        max_nesting_depth=3,
    )
    assert result.status == "failed" and result.failure_reason == "EXECUTION_FAILED"
    assert result.error is not None and "private" in result.error


@pytest.mark.parametrize("timeout", [1, 600])
def test_budget_minimum_and_sandbox_policy(timeout: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """Root budget uses definition timeout and enforced sandbox despite client false."""
    clock = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: clock[0])
    definition = leaf("draft")
    definition.features.timeout = timeout
    execution = prepare(definition)
    assert execution.prepared.target.node.config["sandboxed"] is True

    def fake_sandbox(*a: Any, **kw: Any) -> dict:
        clock[0] = 611.0 if timeout == 600 else 12.0
        return {"value": "v1"}

    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", fake_sandbox)
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.failure_reason == "TIMEOUT"


def test_root_counts_toward_runtime_depth() -> None:
    """Runtime refuses the third level when the injected depth is two."""
    facts = {("child", 1): caller("child", child_id="leaf"), ("leaf", 1): leaf("leaf")}
    result = _execute_node_debug(prepare(caller("draft"), selected=facts), deps=NodeDeps(), max_nesting_depth=2)
    assert result.status == "failed" and result.failure_reason == "EXECUTION_FAILED"
    assert [r.workflow_id for r in result.runs] == ["draft", "child"]


def test_child_fanout_keeps_exact_versions() -> None:
    """Real parallel compiled branches consume two pins of one child workflow."""
    child = WorkflowDefinition(
        workflow_id="child",
        entry_point="seed",
        outputs=[FieldDef(key="value")],
        nodes=[
            debug_python("seed"),
            Node(key="one", type="subworkflow", config={"workflow_id": "leaf", "version": 1, "inputs_mapping": {}}),
            Node(key="two", type="subworkflow", config={"workflow_id": "leaf", "version": 2, "inputs_mapping": {}}),
            debug_python("join", "${nodes.one.outputs.value}/${nodes.two.outputs.value}"),
        ],
        edges=[
            Edge(source="seed", target="one"),
            Edge(source="seed", target="two"),
            Edge(source="one", target="join"),
            Edge(source="two", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    child.nodes[-1].outputs = [FieldDef(key="value", type=FieldType.str)]
    bind_result(child, source="join", bindings={"value": {"ref": ["nodes", "join", "outputs", "value"]}})
    result = _execute_node_debug(
        prepare(
            caller("draft"),
            selected={
                ("child", 1): child,
                ("leaf", 1): leaf("leaf"),
                ("leaf", 2): leaf("leaf", version=2, value="v2"),
            },
        ),
        deps=NodeDeps(),
        max_nesting_depth=3,
    )
    assert result.status == "success" and result.outputs == {"value": "v1/v2"}
    assert sorted(r.base_version for r in result.runs if r.workflow_id == "leaf") == [1, 2]
    assert [n.node_key for n in result.nodes].count("join") == 1


def test_chat_history_is_explicit_and_task_child_bootstrap_is_independent(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mapped history text is an input; child sys and node channels stay independent."""
    child = leaf("child")
    child.inputs = [FieldDef(key="marker")]
    child.nodes[0] = debug_python(value={"ref": ["input", "marker"]})
    child.nodes[0].outputs = [FieldDef(key="value", type=FieldType.str)]
    child.nodes[1].inputs["value"] = {"ref": ["nodes", "emit", "outputs", "value"]}
    root = caller("draft")
    root.kind = "chat"
    root.features.memory = MemoryConfig(enabled=True, strategy="window", window=1)
    root.nodes[0].config["inputs_mapping"] = {"marker": {"ref": ["sys", "history_text"]}}
    initial_states: list = []
    original = registry_module.build_initial_state

    def observe(definition: Any, payload: dict, *, secrets_env: Any) -> dict:
        state = original(definition, payload, secrets_env=secrets_env)
        initial_states.append(state)
        return state

    monkeypatch.setattr(registry_module, "build_initial_state", observe)
    result = _execute_node_debug(
        prepare(
            root,
            selected={("child", 1): child},
            context={"history": [{"role": "user", "content": "old"}, {"role": "assistant", "content": "last"}]},
        ),
        deps=NodeDeps(),
        max_nesting_depth=3,
    )
    assert result.status == "success" and result.outputs == {"value": 'assistant: "last"'}
    assert len(initial_states) == 1
    assert "history" not in initial_states[0]["sys"] and "iteration_index" not in initial_states[0]["sys"]
    assert initial_states[0]["nodes__emit__outputs"] == {}
    assert initial_states[0]["input"] == {"marker": 'assistant: "last"'}


def test_unrelated_persistence_dependencies_are_not_used() -> None:
    """Host always replaces injected recorder, workflow runner and SSE sink."""
    recorder = Recorder()
    calls: list = []
    result = _execute_node_debug(
        prepare(caller("draft"), selected={("child", 1): leaf()}),
        deps=NodeDeps(recorder=recorder, workflow_runner=lambda *a: calls.append(a) or {}),
        max_nesting_depth=3,
    )
    assert result.status == "success" and calls == []
    assert recorder.started == [] and recorder.finished == []


@pytest.mark.parametrize("bad", ["chat", "cycle", "missing_pin"])
def test_related_bad_nesting_is_rejected_without_runnable(bad: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Target admission keeps formal nesting safety ahead of any executable factory."""
    root = caller("draft", pin=None if bad == "missing_pin" else 1)
    child = caller("child", child_id="draft") if bad == "cycle" else leaf()
    if bad == "chat":
        child.kind = "chat"
    counts: list = []
    monkeypatch.setattr("app.workflow.graph_builder.create_node", lambda *a, **kw: counts.append(a))
    target, report = _analyze_debug_target(
        root,
        node_key="call_child",
        allow_pin=False,
        ctx=ValidationContext(
            known_workflows={
                "child": WorkflowMeta(workflow_id="child", kind=child.kind, versions=[1]),
                "draft": WorkflowMeta(workflow_id="draft", kind="task", versions=[1]),
            },
            workflow_versions={"child": {1: child}, "draft": {1: root}},
        ),
    )
    assert target is None and not report.ok and counts == []


def test_foreach_item_literal_and_metadata() -> None:
    """A body receives only its supplied literal item and public zero-based index."""
    literal = {"ref": ["sys", "run_id"], "text": "${not_resolved}"}
    execution = prepare(
        debug_body({"ref": ["sys", "iteration_item"]}),
        key="emit",
        context={"iteration_item": literal, "iteration_index": 3},
    )
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.outputs == {"value": literal}
    assert len(result.nodes) == 1 and result.nodes[0].iteration_index == 3


@pytest.mark.parametrize("value", [float("nan"), {"x": list(range(10000))}])
def test_arbitrary_real_output_is_omitted_without_changing_terminal(
    value: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The formal output gate runs before independent bounded display projection."""
    execution = prepare(debug_definition())
    execution.prepared.limits.result_bytes = 1024
    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", lambda *a, **kw: {"value": value})
    result = _execute_node_debug(execution, deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success" and result.outputs is None and result.result_omitted
    assert result.projection_issues


def test_cyclic_real_output_is_omitted_without_stringification(monkeypatch: pytest.MonkeyPatch) -> None:
    """Finite display rejects cycles even though formal json output accepts them."""
    value: dict = {}
    value["cycle"] = value
    monkeypatch.setattr("app.workflow.nodes.python_node.run_sandboxed", lambda *a, **kw: {"value": value})
    result = _execute_node_debug(prepare(debug_definition()), deps=NodeDeps(), max_nesting_depth=3)
    assert result.status == "success" and result.outputs is None and result.result_omitted
    assert any(issue.kind == "non_json_value" for issue in result.projection_issues)


def _http_request_admission(values: dict[str, Any]) -> tuple[PreparedNodeDebug, DebugExecuteRequest]:
    """Build legal source declarations whose bound HTTP values need semantic checks."""
    definition = WorkflowDefinition(
        workflow_id="draft",
        entry_point="fetch",
        inputs=[
            FieldDef(key=f"request_{key}", type=FieldType.str if key in {"method", "url"} else FieldType.json)
            for key in values
        ],
        nodes=[Node(key="fetch", type="http", inputs={key: {"ref": ["input", f"request_{key}"]} for key in values})],
    )
    target, report = _analyze_debug_target(definition, node_key="fetch", ctx=ValidationContext(), allow_pin=False)
    assert report.ok and target is not None
    prepared = PreparedNodeDebug(
        target, {}, _debug_definition_hash(target.definition), prepare(leaf("limits")).prepared.limits
    )
    request = DebugExecuteRequest(
        definition=target.definition,
        definition_hash=prepared.definition_hash,
        bindings=[{"path": ["input", f"request_{key}"], "value": value} for key, value in values.items()],
    )
    return prepared, request


@pytest.mark.parametrize(
    "invalid",
    [
        {"method": "BOGUS"},
        {"url": ""},
        {"headers": ["unsafe-value"]},
        {"params": "unsafe-value"},
        {"query": ["unsafe-value"]},
        {"params": None, "query": "unsafe-value"},
    ],
)
def test_http_actual_invalid_fields_rejected_without_run_or_capability(
    monkeypatch: pytest.MonkeyPatch, invalid: dict
) -> None:
    """Formal HTTP semantic rejection must precede every run and capability."""
    prepared, request = _http_request_admission({"url": "https://example.invalid", **invalid})
    calls: list[str] = []

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        calls.append("forbidden")
        raise AssertionError("pure prepare cannot construct nodes or use capabilities")

    monkeypatch.setattr("app.workflow.graph_builder.create_node", forbidden)
    monkeypatch.setattr(HTTPNode, "__init__", forbidden)
    monkeypatch.setattr(MemoryRunRecorder, "start_run", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    monkeypatch.setattr("httpx.request", forbidden)
    execution, report = _prepare_node_debug_execution(prepared, request, secrets_env={}, created_by="tester")
    assert execution is None and not report.ok
    assert [(issue.code, issue.path) for issue in report.issues] == [
        ("DEBUG_INPUT_INVALID", ("definition", "nodes", "0", "inputs"))
    ]
    assert "unsafe-value" not in report.model_dump_json() and "BOGUS" not in report.model_dump_json()
    assert calls == []


@pytest.mark.parametrize(
    "values,method,headers,params",
    [
        ({}, "POST", None, None),
        ({"method": "GET", "headers": {"x": "value"}, "query": {"q": 1}}, "GET", {"x": "value"}, {"q": 1}),
        ({"params": None, "query": {"q": 2}}, "POST", None, {"q": 2}),
        ({"params": {}, "query": "ignored", "headers": {}}, "POST", None, None),
        ({"params": {"p": 3}, "query": ["ignored"]}, "POST", None, {"p": 3}),
    ],
)
def test_http_pure_admission_matches_formal_defaults_and_alias(
    values: dict, method: str, headers: Any, params: Any
) -> None:
    """Legal fields retain formal default POST, empty maps and params precedence."""
    prepared, request = _http_request_admission({"url": "https://example.invalid", **values})
    execution, report = _prepare_node_debug_execution(prepared, request, secrets_env={}, created_by="tester")
    assert report.ok and execution is not None
    node = HTTPNode(key="fetch", config={}, inputs=prepared.target.node.inputs)
    actual = node._resolve_request(VarPool(execution.state))
    assert (actual.method, actual.url, actual.headers, actual.params) == (
        method,
        "https://example.invalid",
        headers,
        params,
    )
