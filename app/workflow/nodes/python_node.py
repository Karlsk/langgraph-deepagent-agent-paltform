"""Generic ``python`` code node: sandboxed or trusted in-process ``def main`` execution.

Config is exactly ``code`` plus ``sandboxed`` (S14 extra="forbid"); the v1
``entry`` loader, ``state_keys`` write channel and dot-path ``inputs`` map are
gone (spec-p2 TC-P2-07, CONTRACT-v2 §11.2). Input variables come from ``inputs``
in the unified value syntax and are passed as ``main(**resolved)`` keyword
arguments; the returned dict is gated by the declared outputs contract
(CONTRACT §4.7/§4.8).

``code`` runs in one of two ways, selected by ``sandboxed`` (S22):

- ``sandboxed: true`` — a child process with an AST pre-check, a restricted
  builtins whitelist, a timeout and self-applied rlimits (``app/workflow/sandbox.py``).
  The code sees no implicit state: the sandbox receives an empty state and only
  the resolved input variables.
- ``sandboxed: false`` (default) — in-process ``exec`` of repository-owned code.
  Trust boundary unchanged: whoever can write these YAML files can already
  change the code.

The save-time AST contract (``def main`` presence, params vs ``inputs`` keys,
literal ``return`` keys vs declared outputs) lives in
``validation.check_contracts`` (PYTHON_* issue codes). Logs are summary-only
(H6/S15: code length or error, never the code body).
"""

from __future__ import annotations

import ast
import time
from typing import Any, override

import structlog
from pydantic import BaseModel, ConfigDict, model_validator

from app.workflow.dsl import FieldDef
from app.workflow.models import ExecutionLog, PythonNodeError, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps
from app.workflow.sandbox import run_sandboxed
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)


class PythonConfig(BaseModel):
    """Python node configuration: ``code`` + ``sandboxed`` only (S14 extra="forbid")."""

    model_config = ConfigDict(extra="forbid")

    code: str
    sandboxed: bool = False

    @model_validator(mode="after")
    def _check_syntax(self) -> PythonConfig:
        """Reject code that does not parse (ValueError -> pydantic ValidationError)."""
        try:
            ast.parse(self.code)
        except SyntaxError as exc:
            msg = f"PythonConfig: code failed to parse: {exc.msg}"
            raise ValueError(msg) from exc
        return self


class PythonNode(BaseNode):
    """Generic code-execution node registered as plugin type ``python`` (K5/R4)."""

    def __init__(
        self,
        key: str,
        config: PythonConfig | dict[str, Any],
        inputs: dict[str, Any],
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Validate config up front (S14); execution is deferred to execute()."""
        cfg = config if isinstance(config, PythonConfig) else PythonConfig(**config)
        super().__init__(key, "python", cfg.model_dump(), outputs, deps)
        self._py_config = cfg
        self.inputs = dict(inputs)

    @override
    def validate_config(self) -> None:
        """§4.8: python must declare a non-empty outputs contract (return强校验)."""
        if not self.outputs:
            msg = (
                f"PythonNode '{self.key}': outputs must declare at least one FieldDef — "
                "python return values are contract-checked"
            )
            raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """R3 pipeline: resolve inputs by value syntax, run ``main``, log summary only."""
        started = time.perf_counter()
        output: dict[str, Any] = {}
        try:
            resolved = {name: resolve_value(value, pool) for name, value in self.inputs.items()}
            output = self._run(resolved)
            self._log(output, (time.perf_counter() - started) * 1000, error=None)
        except Exception as exc:
            # 异常分支：记录后重抛（H2/R6，禁止死 except）
            self._log(output, (time.perf_counter() - started) * 1000, error=str(exc))
            logger.exception("python_node_execution_failed", node=self.key, error=str(exc))
            raise
        return output

    def _run(self, resolved: dict[str, Any]) -> dict[str, Any]:
        """Sandboxed child process or trusted in-process ``main(**resolved)`` (S22)."""
        cfg = self._py_config
        if cfg.sandboxed:
            return self._ensure_dict(run_sandboxed(cfg.code, {}, inputs=resolved))
        namespace: dict[str, Any] = {}
        exec(cfg.code, namespace)  # noqa: S102 — trusted repository-owned code by design
        main_fn = namespace.get("main")
        if main_fn is None:
            msg = f"PythonNode '{self.key}': code defines no 'main' function"
            raise PythonNodeError(msg)
        return self._ensure_dict(main_fn(**resolved))

    def _ensure_dict(self, result: Any) -> dict[str, Any]:
        """Node output must be a dict; None is reported as a missing return."""
        if result is None:
            msg = f"PythonNode '{self.key}': main() must return a dict"
            raise PythonNodeError(msg)
        if not isinstance(result, dict):
            msg = f"PythonNode '{self.key}': output must be a dict, got {type(result).__name__}"
            raise PythonNodeError(msg)
        return result

    def _log(self, output: dict[str, Any], execution_time_ms: float, error: str | None) -> None:
        """Write an ExecutionLog whose data is a summary only (S15/H6: never the code body)."""
        cfg = self._py_config
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type=self.node_type,
                input_data={"mode": "code", "code_chars": len(cfg.code), "sandboxed": cfg.sandboxed},
                output_data={"output_keys": sorted(output)},
                execution_time_ms=execution_time_ms,
                error=error,
            )
        )


# 模块底部自注册（K5 插件路径；factory 底部 import 本模块触发注册，R4 不加内置分支）
register_node_type("python", PythonNode)
