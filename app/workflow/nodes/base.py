"""Node infrastructure: abstract BaseNode and the single runnable template.

CONTRACT §4.7: BaseNode is the abstract contract for every workflow node; the
frozen ``build_runnable`` template is the single execution unit (K4), and
``_validate_outputs_contract`` is the single-point outputs gate
(ContractMismatchError). V-15: nodes hold no cross-run mutable instance state,
so execution logs reach the ContextVar run collector only (H3/S11).

Dependency red-line: no network / model invocation logic lives here.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from contextvars import ContextVar, Token
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4

from langchain_core.runnables import Runnable, RunnableLambda

from app.workflow._audit import _NODE_META, _RUN_CONTEXT, _record_best_effort
from app.workflow._events import _EVENT_SINK, _emit_with_fallback, _sanitize_event_data
from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import ContractMismatchError, ExecutionLog
from app.workflow.ports import NodeDeps, NodeMeta, RunEvent
from app.workflow.rules import _check_deadline
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool, channel_name_for


@runtime_checkable
class RunLogCollectorLike(Protocol):
    """运行级日志收集器接口（registry 执行链提供实现，H3）."""

    def add(self, log: ExecutionLog) -> None: ...  # noqa: D102 — protocol stub per CONTRACT §4.7


_RUN_COLLECTOR: ContextVar[RunLogCollectorLike | None] = ContextVar("workflow_run_collector", default=None)


def set_run_collector(collector: RunLogCollectorLike | None) -> Token[RunLogCollectorLike | None]:
    """设置当前运行级收集器，返回复位 token（S11 配对纪律）."""
    return _RUN_COLLECTOR.set(collector)


def get_run_collector() -> RunLogCollectorLike | None:
    """获取当前运行级收集器（无则 None）."""
    return _RUN_COLLECTOR.get()


def _utcnow_iso() -> str:
    """UTC timestamp for node meta (finished_at)."""
    return datetime.now(timezone.utc).isoformat()


class BaseNode(ABC):
    """Abstract base class for all workflow nodes (CONTRACT §4.7)."""

    key: str
    node_type: str
    config: dict[str, Any]
    outputs: list[FieldDef]
    deps: NodeDeps | None

    def __init__(
        self,
        key: str,
        node_type: str,
        config: dict[str, Any],
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Store node identity, static config, outputs contract and injected deps."""
        self.key = key
        self.node_type = node_type
        self.config = config
        self.outputs = list(outputs) if outputs else []
        self.deps = deps
        self._audit_inputs: dict[str, Any] = {}
        self._audit_loop_channel: str | None = None

    @abstractmethod
    def validate_config(self) -> None:
        """Raise WorkflowValidationError on invalid config (incl. outputs static checks)."""

    @abstractmethod
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Run against the pool and return the outputs dict (keys ⊆ declared contract)."""

    def build_runnable(self) -> Runnable:
        """唯一执行单元（K4，CONTRACT §4.7 冻结模板）."""

        def _fn(state: dict) -> dict:
            pool = VarPool(state, writer_key=self.key)
            ctx = _RUN_CONTEXT.get()
            recorder = self.deps.recorder if self.deps is not None else None
            # Compiler-owned membership selects this invocation's cursor. The
            # detached serial/Send view never reads another worker's sys state.
            cursor = state.get(self._audit_loop_channel, {}) if self._audit_loop_channel else None
            meta = NodeMeta(
                iteration_index=int(cursor.get("index", 1)) - 1 if cursor is not None else None,
                execution_id=uuid4().hex,
            )
            token = _NODE_META.set(meta)
            out: dict[str, Any] | None = None
            error: str | None = None
            started = False
            started_at = datetime.now(timezone.utc)
            try:
                if ctx is not None:
                    # Audit resolution must not introduce a new business failure.
                    # The node's own resolver retains authority over invalid refs.
                    try:
                        inputs = {key: resolve_value(value, pool) for key, value in self._audit_inputs.items()}
                    except Exception:  # noqa: BLE001 — audit must not override node resolution
                        inputs = {}
                    started = True
                    if recorder is not None:
                        _record_best_effort(recorder.start_node, ctx.run_id, self.key, self.node_type, inputs)
                    _emit_with_fallback(
                        RunEvent(
                            type="node_started",
                            run_id=ctx.run_id,
                            node_key=self.key,
                            node_type=self.node_type,
                            status="running",
                            execution_id=meta.execution_id,
                            iteration_index=meta.iteration_index,
                            workflow_id=ctx.workflow_id,
                            workflow_version=ctx.workflow_version,
                            root_run_id=ctx.root_run_id,
                            parent_run_id=ctx.parent_run_id,
                            parent_node_key=ctx.parent_node_key,
                        ),
                        self.deps.event_sink if self.deps is not None else None,
                    )
                _check_deadline()
                out = self.execute(pool)
                _check_deadline()
                _validate_outputs_contract(self, out)
                for k, v in out.items():
                    pool.set(k, v)
                pool.set_meta("finished_at", _utcnow_iso())
                updates = pool.drain()
                output_channel, _ = channel_name_for(("nodes", self.key, "outputs"))
                updates[output_channel] = deepcopy(out)
                _check_deadline()
                return updates
            except Exception as exc:
                error = f"{type(exc).__name__}: {exc}"
                raise
            finally:
                try:
                    if started and ctx is not None:
                        if recorder is not None:
                            _record_best_effort(recorder.finish_node, ctx.run_id, self.key, out, error, meta)
                        if _EVENT_SINK.get() is not None or (
                            self.deps is not None and self.deps.event_sink is not None
                        ):
                            _emit_with_fallback(
                                RunEvent(
                                    type="node_finished",
                                    run_id=ctx.run_id,
                                    node_key=self.key,
                                    node_type=self.node_type,
                                    outputs=_sanitize_event_data(out) if out is not None else None,
                                    iteration_index=meta.iteration_index,
                                    duration_ms=(datetime.now(timezone.utc) - started_at).total_seconds() * 1000,
                                    status="failed" if error is not None else "success",
                                    execution_id=meta.execution_id,
                                    workflow_id=ctx.workflow_id,
                                    workflow_version=ctx.workflow_version,
                                    root_run_id=ctx.root_run_id,
                                    parent_run_id=ctx.parent_run_id,
                                    parent_node_key=ctx.parent_node_key,
                                    sub_run_id=meta.sub_run_id,
                                    attempt=meta.attempt,
                                    error=_sanitize_event_data(error) if error is not None else None,
                                ),
                                self.deps.event_sink if self.deps is not None else None,
                            )
                finally:
                    _NODE_META.reset(token)

        return RunnableLambda(_fn)

    def log_execution(self, execution_log: ExecutionLog) -> None:
        """Mirror one log into the current run collector (V-15: no instance history)."""
        collector = get_run_collector()
        if collector is not None:
            collector.add(execution_log)


def _check_field(path: str, field: FieldDef, value: Any) -> list[str]:
    """Return violation messages for one declared output field (empty = ok)."""
    if field.type == FieldType.str:
        return [] if isinstance(value, str) else [f"{path} expects str, got {type(value).__name__}"]
    if field.type == FieldType.int:
        if isinstance(value, int) and not isinstance(value, bool):
            return []
        return [f"{path} expects int, got {type(value).__name__}"]
    if field.type == FieldType.float:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return []
        return [f"{path} expects float, got {type(value).__name__}"]
    if field.type == FieldType.bool:
        return [] if isinstance(value, bool) else [f"{path} expects bool, got {type(value).__name__}"]
    if field.type == FieldType.object and field.fields:
        if not isinstance(value, Mapping):
            return [f"{path} expects object, got {type(value).__name__}"]
        problems: list[str] = []
        for sub in field.fields:
            if sub.key not in value:
                if sub.required:
                    problems.append(f"{path}.{sub.key} is missing")
            else:
                problems.extend(_check_field(f"{path}.{sub.key}", sub, value[sub.key]))
        return problems
    return []  # list/dict/json/object-without-fields: presence only (宽松)


def _validate_outputs_contract(node: BaseNode, out: dict) -> None:
    """单点 outputs 契约校验（CONTRACT §4.7）.

    空契约豁免；str/int/float/bool 严格（bool 不算 int/float，float 放宽收 int）；
    list/dict/json 宽松（只验 key 存在）；object 验已声明子键。顶层 key 集合必须与
    声明一致（缺只计 required 字段）；违例 → ContractMismatchError（列多/缺/类型）。
    """
    if not node.outputs:
        return
    declared = {field.key: field for field in node.outputs}
    extra = sorted(set(out) - set(declared))
    missing = sorted(key for key, field in declared.items() if field.required and key not in out)
    if extra or missing:
        parts: list[str] = []
        if missing:
            parts.append(f"missing keys: {missing}")
        if extra:
            parts.append(f"unexpected keys: {extra}")
        msg = f"node {node.key!r} outputs violate the declared contract ({'; '.join(parts)})"
        raise ContractMismatchError(msg)
    problems: list[str] = []
    for key, field in declared.items():
        if key in out:
            problems.extend(_check_field(key, field, out[key]))
    if problems:
        msg = f"node {node.key!r} outputs violate the declared contract: {', '.join(problems)}"
        raise ContractMismatchError(msg)
