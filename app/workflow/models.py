"""Workflow engine exception family and shared execution records.

Single point of definition for every engine exception (CONTRACT §5) and the
per-node execution log entry carried through RunResult. The DSL data models
live in ``app.workflow.dsl`` (schema 2); the v1 YAML models retired with the
v1 engine.

Dependency red-line: this module imports ONLY pydantic and stdlib.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class WorkflowEngineError(Exception):
    """Common base class for every engine exception."""


class ConfigError(WorkflowEngineError):
    """Configuration error, e.g. a required env secret is missing."""


class WorkflowNotFoundError(WorkflowEngineError):
    """Unknown workflow_id."""


class ConditionNotMatchedError(WorkflowEngineError):
    """No conditional edge matched during routing."""


class LLMNodeError(WorkflowEngineError):
    """LLM invocation failure, including retry exhaustion."""


class HTTPNodeError(WorkflowEngineError):
    """HTTP invocation failure, including retry exhaustion and explicit mock miss."""


class PythonNodeError(WorkflowEngineError):
    """Python code node failure: bad config, entry loading or non-dict output."""


class WorkflowValidationError(WorkflowEngineError):
    """Registration-time definition validation failure, mapped to HTTP 422 (S6).

    Carries two causes: SSRF-rejecting HTTP node URLs (spec-20) and sandbox AST
    pre-check rejections (S22).
    """


class NestedWorkflowError(WorkflowEngineError):
    """Nesting guard tripped (S23): a reference cycle, or ``max_nesting_depth`` exceeded.

    The message always carries the full run stack (``a -> b -> a``) so the offending
    YAML can be found without re-running. Raised before recursing, never as a
    ``RecursionError`` — that is not part of this family and would escape the CLI's
    ``except WorkflowEngineError`` classification.
    """


class MissingRefError(WorkflowEngineError):
    """Runtime reference miss on a value ref / template / condition operand.

    Replaces the v1 dot-path helper's silent-None behaviour (CONTRACT §5, §11.1).
    """


class InvalidRefError(WorkflowEngineError):
    """Illegal reference shape (non-str segments, bad root, truncated node path).

    Save-time shapes surface as ValidationIssue; this class covers runtime shape
    errors and validator internals (CONTRACT §5).
    """


class WriteOutOfScopeError(WorkflowEngineError):
    """Write on a read-only pool or outside the writer's own namespace."""


class ContractMismatchError(WorkflowEngineError):
    """Node return value does not match its declared outputs contract."""


class LoopLimitExceededError(WorkflowEngineError):
    """max_iterations hit while ``raise_on_max`` is enabled."""


class WorkflowRuleError(WorkflowEngineError):
    """Nesting rule violation detected at runtime (spec-p4 double check)."""


class ExecutionLog(BaseModel):
    """Log entry describing one node execution."""

    node_name: str
    node_type: str
    timestamp: datetime = Field(default_factory=datetime.now)
    input_data: dict
    output_data: dict
    execution_time_ms: float
    error: str | None = None


@dataclass(frozen=True)
class RunResult:
    """Immutable outcome of a single workflow run (v1 shape + version/root columns)."""

    workflow_id: str
    run_id: str
    output: dict[str, Any]
    execution_logs: list[ExecutionLog]
    started_at: datetime
    finished_at: datetime
    status: Literal["success", "failed"] = "success"
    error_message: str | None = None
    workflow_version: int = 1
    root_run_id: str = ""

    @property
    def duration_ms(self) -> float:
        """Wall-clock duration of the run in milliseconds."""
        return (self.finished_at - self.started_at).total_seconds() * 1000.0
