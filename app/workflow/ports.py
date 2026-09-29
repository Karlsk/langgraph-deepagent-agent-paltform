"""Injection ports for the workflow engine (CONTRACT §3 red line 4, §4.12).

The engine is self-contained: it must never import ``app.core.*`` / ``app.api.*``
/ ``app.services.*``. Capability reaches nodes as opaque callables bundled in
``NodeDeps`` (composition root ``app/api`` / registry assembly), so engine
modules annotate without acquiring any dependency on the host.

Dependency red-line (§4.12): this module imports only stdlib/typing and the
shared pure-data ``app.workflow.models`` module. It never imports registry or
other engine behavior modules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from app.workflow.models import RunResult

# (provider_ref, overrides) -> chat model client.
#
# ``provider_ref`` is the ``"<provider_name>/<model_name>"`` reference stored in
# ``LLMConfig.provider_ref``. ``overrides`` carries node-level parameters
# (``temperature``, and ``max_tokens`` when set) that take precedence over the
# provider-side ``ModelConfig.extra_params``.
#
# The returned object must support ``invoke(messages, config=...)``; the engine
# reads its response for content and usage. Credentials never cross this boundary as data — the
# callable closes over whatever store it needs, which keeps ``api_key`` out of
# node config, YAML and logs (H6).
ChatModelFactory = Callable[[str, dict[str, Any]], Any]

# (workflow_id, input_data, caller_label) -> inner run result envelope.
#
# ``caller_label`` is the key of the node making the call. The envelope has
# exactly three frozen keys: ``output`` (dict), ``run_id`` (str) and
# ``inner_log_count`` (int). ``output`` is the inner run's whole output dict;
# ``run_id`` and ``inner_log_count`` exist only on the inner run and ride back
# purely for the audit summary (S24).
WorkflowRunner = Callable[[str, dict[str, Any], str], dict[str, Any]]

# (tool_names, mcp_server_names) -> list of resolved BaseTool instances.
#
# The composition root builds this callable, closing over the DB session
# factory and the builtin tool list. Either or both arguments may be None; the
# resolver unions the results.
ToolResolver = Callable[[list[str] | None, list[str] | None], list[Any]]


class RunRecorder(Protocol):
    """引擎层审计端口（宿主注入 DB 实现，引擎不得 import app.core/app.models）."""

    def start_run(self, ctx: RunContext) -> None: ...  # noqa: D102 — protocol stub per CONTRACT §4.12

    def finish_run(self, run_id: str, result: RunResult) -> None: ...  # noqa: D102 — protocol stub per CONTRACT §4.12

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None: ...  # noqa: D102 — protocol stub per CONTRACT §4.12

    def finish_node(  # noqa: D102 — protocol stub per CONTRACT §4.12
        self,
        run_id: str,
        node_key: str,
        outputs: dict | None,
        error: str | None,
        meta: NodeMeta,
    ) -> None: ...


class EventSink(Protocol):
    """SSE 事件端口（P6）."""

    def emit(self, event: RunEvent) -> None: ...  # noqa: D102 — protocol stub per CONTRACT §4.12


class Neo4jQueryPort(Protocol):
    """图数据库查询端口（v2.1.0，spec-p7；实现 = 宿主注入，引擎只依赖此协议）."""

    def run(  # noqa: D102 — protocol stub per CONTRACT §4.12
        self,
        *,
        graph_db: str,
        function: str,
        graph_db_name: str,
        event_name: str,
        current_node: str | None = None,
    ) -> str: ...


class NodeDeps:
    """节点依赖包（组合根一次性注入，AD-V2-19）."""

    def __init__(
        self,
        *,
        chat_model_factory: ChatModelFactory | None = None,
        workflow_runner: WorkflowRunner | None = None,
        tool_resolver: ToolResolver | None = None,
        recorder: RunRecorder | None = None,
        event_sink: EventSink | None = None,
        callbacks: list[Any] | None = None,
        neo4j: Neo4jQueryPort | None = None,
    ) -> None:
        """Store the seven injection slots; anything unused stays None."""
        self.chat_model_factory = chat_model_factory
        self.workflow_runner = workflow_runner
        self.tool_resolver = tool_resolver
        self.recorder = recorder
        self.event_sink = event_sink
        self.callbacks = callbacks
        self.neo4j = neo4j


@dataclass
class RunContext:
    """Run-level audit context (frozen from spec-p3 §3)."""

    run_id: str
    workflow_id: str
    workflow_version: int = 1
    kind: str = "task"  # chat | task
    mode: str = "release"  # debug | release | single_node
    trigger: str = "api"  # api | chat | subworkflow
    root_run_id: str = ""  # 自身为根时 = run_id
    parent_run_id: str | None = None
    parent_node_key: str | None = None
    session_id: str | None = None
    trace_id: str = ""
    definition_snapshot: str = ""  # 本次运行的完整 YAML
    created_by: str | None = None
    input_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class NodeMeta:
    """Per-node-run metadata (frozen from spec-p3 §3)."""

    attempt: int = 1
    iteration_index: int | None = None
    sub_run_id: str | None = None  # subworkflow 节点 -> 子 run
    span_id: str | None = None
    tokens: dict[str, int] | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    execution_id: str | None = None


@dataclass
class RunEvent:
    """P6 EventSink 载荷."""

    type: str  # node_started | node_finished | run_finished
    run_id: str = ""
    node_key: str | None = None
    node_type: str | None = None
    outputs: dict | None = None
    iteration_index: int | None = None
    duration_ms: float | None = None
    status: str | None = None
    execution_id: str | None = None
    workflow_id: str | None = None
    workflow_version: int | None = None
    root_run_id: str | None = None
    parent_run_id: str | None = None
    parent_node_key: str | None = None
    sub_run_id: str | None = None
    attempt: int | None = None
    error: str | None = None
    content: str | None = None
