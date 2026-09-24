"""``subworkflow`` node: composition through an injected runner (CONTRACT §4.8).

The node never sees the registry: it holds an opaque ``WorkflowRunner`` callable
in ``NodeDeps`` that ``WorkflowRegistry`` binds to its own ``_run_nested``, which
owns the cycle and depth guards (S23) and the inner-run audit (S24). Keeping the
registry out of ``nodes/*`` is dependency red-line 2.

v2 shape (spec-p4 §3 config, CONTRACT §11.3): ``inputs_mapping`` values are
unified value syntax resolved against the VarPool, so a dangling reference
raises MissingRefError instead of being silently skipped, and v1's implicit
input inheritance plus its dot-path ``input_map`` are gone. The node returns the
inner run's whole ``output`` dict; the frozen §4.7 template writes it into this
node's private outputs channel, which is what makes v1's per-node result magic
key and its clobber guard structurally unnecessary (§11.1). The outputs contract
is the child's contract, synced at save time in P4 — nothing is materialized
here.

S24/H6/S15: logs carry the mapping keys and the inner summary, never payloads.
``timeout`` is part of the frozen config but is enforced by the runner side
(spec-p4), not here: the §4.12 port signature carries no timeout argument.

Dependency red-line: never import registry / graph_builder (nodes know nothing
about graphs); never import app.core.* (engine self-contained).
"""

from __future__ import annotations

import time
from typing import Any, override

import structlog
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.workflow.dsl import FieldDef
from app.workflow.models import ConfigError, ExecutionLog, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps, WorkflowRunner
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)


class SubWorkflowNodeConfig(BaseModel):
    """Reference to another registered workflow (spec-p4 §3, S14 extra='forbid')."""

    model_config = ConfigDict(extra="forbid")

    workflow_id: str
    version: int | None = None  # None => 该流当前最新快照（保存时固化，spec-p4）
    inputs_mapping: dict[str, Any] = Field(default_factory=dict)  # 子 inputs key -> 值语法
    timeout: int = 600

    @field_validator("workflow_id")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        """A blank id would only fail much later, at run time, so it is rejected here."""
        stripped = value.strip()
        if not stripped:
            msg = "SubWorkflowNodeConfig.workflow_id must be a non-empty string"
            raise ValueError(msg)
        return stripped


class SubWorkflowNode(BaseNode):
    """Runs another registered workflow; plugin type ``subworkflow`` (K5/R4)."""

    def __init__(
        self,
        key: str,
        config: SubWorkflowNodeConfig | dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Validate the config shape and keep the outputs contract as declared (P4 syncs it)."""
        cfg = config if isinstance(config, SubWorkflowNodeConfig) else SubWorkflowNodeConfig(**config)
        super().__init__(key, "subworkflow", cfg.model_dump(), list(outputs) if outputs else [], deps)
        self._sub_config = cfg
        self.inputs = dict(inputs or {})

    @override
    def validate_config(self) -> None:
        """Static check: the mapping lives in config, so node inputs must stay empty (§4.8)."""
        if self.inputs:
            msg = f"SubWorkflowNode '{self.key}': node inputs must be empty — declare inputs_mapping in config instead"
            raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Resolve the mapping, call the injected runner and return the inner output dict."""
        started = time.perf_counter()
        envelope: dict[str, Any] = {}
        output: dict[str, Any] = {}
        try:
            payload = self._build_inner_payload(pool)
            envelope = self._runner()(self._sub_config.workflow_id, payload, self.key)
            output = dict(envelope["output"])
            self._log(output, envelope, (time.perf_counter() - started) * 1000, error=None)
        except Exception as exc:
            # 异常分支：记录后重抛（H2/R6，禁止死 except）
            self._log(output, envelope, (time.perf_counter() - started) * 1000, error=str(exc))
            logger.exception("subworkflow_node_execution_failed", node=self.key, error=str(exc))
            raise
        return output

    def _runner(self) -> WorkflowRunner:
        """The runner is registry-injected, so its absence is an assembly error, not a runtime one."""
        runner = self.deps.workflow_runner if self.deps is not None else None
        if runner is None:
            msg = (
                f"SubWorkflowNode '{self.key}' requires a workflow_runner, which WorkflowRegistry "
                "injects. Running this node without one is an assembly error."
            )
            raise ConfigError(msg)
        return runner

    def _build_inner_payload(self, pool: VarPool) -> dict[str, Any]:
        """Resolve every mapping value through the unified value syntax (never mutates the pool)."""
        return {inner_key: resolve_value(value, pool) for inner_key, value in self._sub_config.inputs_mapping.items()}

    def _log(
        self,
        output: dict[str, Any],
        envelope: dict[str, Any],
        execution_time_ms: float,
        error: str | None,
    ) -> None:
        """Summary only (S24): the inner payload and the inner logs are never embedded here."""
        cfg = self._sub_config
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type=self.node_type,
                input_data={
                    "workflow_id": cfg.workflow_id,
                    "version": cfg.version,
                    "mapped_keys": sorted(cfg.inputs_mapping),
                    "timeout": cfg.timeout,
                },
                output_data={
                    "output_keys": sorted(output),
                    "run_id": envelope.get("run_id"),
                    "inner_log_count": envelope.get("inner_log_count", 0),
                },
                execution_time_ms=execution_time_ms,
                error=error,
            )
        )


# 模块底部自注册（K5 插件路径；factory 底部 import 本模块触发注册，R4 不加内置分支）
register_node_type("subworkflow", SubWorkflowNode)
