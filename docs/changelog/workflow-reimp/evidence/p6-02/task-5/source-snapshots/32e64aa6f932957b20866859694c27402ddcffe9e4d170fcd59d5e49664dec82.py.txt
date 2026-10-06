"""``react`` node: ReAct agent loop with value-syntax tools (CONTRACT §4.8).

Inputs are the llm set (``system_prompt`` / ``user_prompt``, or the explicit
``messages`` escape hatch) plus ``tools``, a value-syntax list — so tool names
may be literals, ``${}`` templates or ``{ref}`` leaves resolved against the
VarPool. ``ReactConfig`` adds ``max_iterations`` and ``mcp_servers`` on top of
the llm provider fields. Tools cross the boundary as instances resolved by the
injected ``ToolResolver``; the node never imports app.services.* / app.core.*
(dependency red-line), and the v1 implicit read of the global messages channel
is gone (V-13: only the declared ``inputs.messages`` escape hatch is honoured).

Two P2 interpretations, both contract-neutral:

* ``messages`` is emitted as a JSON-safe transcript (``[{role, content}]`` with
  langchain's ``human`` normalized to ``user``) so the run recorder can persist
  it and a downstream llm node can re-read it through its own escape hatch;
* ``agent.invoke`` is deliberately **not** wrapped in tenacity: a retry would
  replay tool calls, whose side effects are not idempotent. The llm node keeps
  retry ownership for plain chat calls (AD-03).

S15/H6: logs carry summaries only — tool names and counts, never prompts.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, override

import structlog
from langgraph.prebuilt import create_react_agent
from pydantic import Field

from app.workflow._callbacks import _invocation_config
from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import ConfigError, ExecutionLog, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.nodes.llm_node import (
    MESSAGE_TYPES,
    LLMConfig,
    build_chat_client,
    build_chat_messages,
    message_text,
)
from app.workflow.ports import NodeDeps
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)

# One ReAct iteration costs two supersteps (model call + tool call), so the
# langgraph recursion limit is twice the declared iteration budget.
_SUPERSTEPS_PER_ITERATION = 2

DEFAULT_OUTPUTS: list[FieldDef] = [
    FieldDef(key="result", type=FieldType.str),
    FieldDef(key="messages", type=FieldType.list),
]


class ReactConfig(LLMConfig):
    """React node configuration (§4.8: llm provider fields + iteration/tool config)."""

    max_iterations: int = Field(default=10, ge=1, le=100)
    mcp_servers: list[str] = Field(default_factory=list)


def _serialize_transcript(transcript: Any) -> list[dict[str, Any]]:
    """Project agent messages onto JSON-safe ``{role, content}`` entries."""
    serialized: list[dict[str, Any]] = []
    for message in transcript:
        role = getattr(message, "type", None)
        content = getattr(message, "content", None)
        serialized.append(
            {
                "role": "user" if role == "human" else str(role or type(message).__name__.lower()),
                "content": message_text(content if content is not None else ""),
            }
        )
    return serialized


class ReactNode(BaseNode):
    """ReAct agent node: tool-calling loop via create_react_agent (plugin type ``react``)."""

    def __init__(
        self,
        key: str,
        config: ReactConfig | dict[str, Any],
        inputs: dict[str, Any],
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Validate the config shape and materialize the default outputs contract (§4.8)."""
        cfg = config if isinstance(config, ReactConfig) else ReactConfig(**config)
        contract = outputs if outputs is not None else [field.model_copy(deep=True) for field in DEFAULT_OUTPUTS]
        super().__init__(key, "react", cfg.model_dump(), contract, deps)
        self._react_config = cfg
        self.inputs = dict(inputs)

    @override
    def validate_config(self) -> None:
        """Static checks: a tool source exists, ``inputs.tools`` shape and message roles."""
        tools = self.inputs.get("tools")
        if tools is None and not self._react_config.mcp_servers:
            msg = f"ReactNode '{self.key}': at least one of inputs.tools or config.mcp_servers must be declared"
            raise WorkflowValidationError(msg)
        if tools is not None and not isinstance(tools, (list, str, Mapping)):
            msg = f"ReactNode '{self.key}': inputs.tools must be a list of tool names (value syntax allowed)"
            raise WorkflowValidationError(msg)
        declared = self.inputs["messages"] if "messages" in self.inputs else None
        if isinstance(declared, list):
            for item in declared:
                role = item.get("role") if isinstance(item, Mapping) else None
                if isinstance(role, str) and role not in MESSAGE_TYPES:
                    msg = f"ReactNode '{self.key}': unknown message role {role!r}"
                    raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Build messages, resolve tools, run the agent and project the frozen outputs."""
        started = time.perf_counter()
        tool_names: list[str] = []
        sent_count = 0
        transcript: list[dict[str, Any]] = []
        output: dict[str, Any] = {}
        try:
            messages = build_chat_messages(self.inputs, pool, key=self.key, label="ReactNode")
            sent_count = len(messages)
            tool_names = self._resolve_tool_names(pool)
            agent = create_react_agent(
                model=self._build_model(),
                tools=self._resolve_tools(tool_names),
            )
            config = _invocation_config(self.deps.callbacks if self.deps else None)
            config["recursion_limit"] = self._react_config.max_iterations * _SUPERSTEPS_PER_ITERATION
            result = agent.invoke({"messages": messages}, config=config)
            transcript = _serialize_transcript(result.get("messages", []) if isinstance(result, Mapping) else [])
            output = {
                "result": transcript[-1]["content"] if transcript else "",
                "messages": transcript,
            }
            self._log(tool_names, sent_count, transcript, (time.perf_counter() - started) * 1000, error=None)
        except Exception as exc:
            # 异常分支：记录后重抛（H2/R6，禁止死 except）
            self._log(tool_names, sent_count, transcript, (time.perf_counter() - started) * 1000, error=str(exc))
            logger.exception("react_node_execution_failed", node=self.key, error=str(exc))
            raise
        return output

    def _resolve_tool_names(self, pool: VarPool) -> list[str]:
        """Resolve ``inputs.tools`` through the value syntax into concrete tool names."""
        declared = self.inputs.get("tools")
        if declared is None:
            return []
        resolved = resolve_value(declared, pool)
        if not isinstance(resolved, list):
            msg = (
                f"ReactNode '{self.key}': inputs.tools resolved to {type(resolved).__name__}, "
                "expected a list of tool names"
            )
            raise WorkflowValidationError(msg)
        for item in resolved:
            if not isinstance(item, str) or not item:
                msg = f"ReactNode '{self.key}': inputs.tools entries must be non-empty strings, got {item!r}"
                raise WorkflowValidationError(msg)
        return list(resolved)

    def _resolve_tools(self, tool_names: list[str]) -> list[Any]:
        """Hand the names to the injected resolver; both ports are assembly requirements."""
        resolver = self.deps.tool_resolver if self.deps is not None else None
        if resolver is None:
            msg = (
                f"ReactNode '{self.key}' requires a tool_resolver, which the composition root injects. "
                "Running this node without one is an assembly error."
            )
            raise ConfigError(msg)
        resolved = resolver(tool_names or None, self._react_config.mcp_servers or None)
        if not resolved:
            msg = (
                f"ReactNode '{self.key}': tool resolution returned an empty list; "
                "check inputs.tools and config.mcp_servers"
            )
            raise ConfigError(msg)
        return list(resolved)

    def _build_model(self) -> Any:
        """Build the chat client through the shared llm path (S20 provider_ref / env)."""
        return build_chat_client(self._react_config, key=self.key, deps=self.deps, label="ReactNode")

    def _log(
        self,
        tool_names: list[str],
        sent_count: int,
        transcript: list[dict[str, Any]],
        execution_time_ms: float,
        error: str | None,
    ) -> None:
        """Write an ExecutionLog whose data is a summary only (S15/H6: no prompts, no answers)."""
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type=self.node_type,
                input_data={
                    "provider_ref": self._react_config.provider_ref,
                    "tool_count": len(tool_names),
                    "tools": sorted(tool_names),
                    "max_iterations": self._react_config.max_iterations,
                    "message_count": sent_count,
                },
                output_data={
                    "model": self._react_config.model_name,
                    "message_count": len(transcript),
                },
                execution_time_ms=execution_time_ms,
                error=error,
            )
        )


# 模块底部自注册（CONTRACT §4.8；factory 无内置分支，R4）
register_node_type("react", ReactNode)
