"""Persistence models for workflow execution audit (run tree, spec-p3 columns).

Every workflow run (running, success or failure) is stored as a ``WorkflowRun`` row
carrying input, output, execution logs and timing data, plus the run-tree
columns (root/parent/session/trace) landed ahead of spec-p3. Per-node
audit rows live in ``WorkflowNodeRunAsset``.
"""

from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Index, String, Text, text
from sqlmodel import Field

from app.models.base import BaseModel


class WorkflowRun(BaseModel, table=True):
    """One recorded execution of a workflow definition.

    Attributes:
        id: Autoincrement primary key.
        workflow_id: The workflow definition id (indexed for per-workflow listing).
        run_id: Unique run identifier from the engine (unique index for detail lookups).
        status: Run lifecycle (``running`` | ``success`` | ``failed``).
        input_data: The input payload the workflow was invoked with.
        output_data: The workflow's final output state (empty on failure).
        error_message: Failure reason (None on success).
        execution_logs: Per-node execution log entries (structured dicts).
        duration_ms: Wall-clock duration in milliseconds.
        node_count: Number of nodes in the workflow definition at run time.
        created_by: Audit-only identifier of the user who triggered the run.
        root_run_id: Top of the run tree; equals run_id for root runs.
        parent_run_id: Parent workflow run id for sub-workflow runs.
        parent_node_key: Node key in the parent that invoked this run.
        session_id: Chat session id when triggered through an AgentApp session.
        trace_id: Distributed trace id (Langfuse/W3C).
        workflow_version: Definition version pinned by this run.
        kind: Workflow kind at run time ("task" | "chat").
        mode: Execution mode ("debug" | "release" | "single_node").
        trigger: What started the run ("api" | "chat" | "subworkflow").
        definition_snapshot: Rendered definition body at run time.
    """

    __tablename__ = "workflow_runs"  # pyright: ignore[reportAssignmentType]

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    __table_args__ = (Index("ix_workflow_runs_created_at", "created_at"),)

    id: int = Field(default=None, primary_key=True)
    workflow_id: str = Field(index=True)
    run_id: str = Field(unique=True)
    status: str
    input_data: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    output_data: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    error_message: Optional[str] = Field(default=None, sa_column=Column(Text))
    execution_logs: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    duration_ms: float = 0.0
    node_count: int = 0
    created_by: Optional[str] = Field(default=None)
    root_run_id: Optional[str] = Field(default=None, index=True)
    parent_run_id: Optional[str] = Field(default=None)
    parent_node_key: Optional[str] = Field(default=None, max_length=128)
    session_id: Optional[str] = Field(default=None, index=True)
    trace_id: Optional[str] = Field(default=None)
    workflow_version: int = Field(default=1)
    kind: str = Field(default="task", max_length=8)
    mode: str = Field(default="release", max_length=16)
    trigger: str = Field(default="api", max_length=16)
    definition_snapshot: Optional[str] = Field(default=None, sa_column=Column(Text))


class WorkflowNodeRunAsset(BaseModel, table=True):
    """One recorded node execution inside a workflow run (spec-p3 audit).

    Attributes:
        id: Autoincrement primary key.
        run_id: Owning workflow run id (FK CASCADE).
        node_key: Node key from the definition.
        node_type: Node type string.
        attempt: Retry attempt number (1-based).
        iteration_index: Loop iteration index (NULL outside loops).
        sub_run_id: Sub-workflow run id for subworkflow nodes.
        status: Node lifecycle ("running" | "success" | "failed").
        inputs: Sanitized node inputs (keys capped at 500).
        outputs: Truncated node outputs (capped at 10000).
        error: Failure reason (NULL on success).
        span_id: Observability span id.
        started_at / finished_at: Node execution window.
        duration_ms: Wall-clock duration in milliseconds.
        tokens: Token usage dict when the node called an LLM.
        meta: Structured node audit metadata, including warnings.
    """

    __tablename__ = "workflow_node_runs"  # pyright: ignore[reportAssignmentType]

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    run_id: str = Field(
        sa_column=Column(
            String,
            ForeignKey("workflow_runs.run_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    node_key: str = Field(max_length=128)
    node_type: str = Field(max_length=64)
    attempt: int = Field(default=1)
    iteration_index: Optional[int] = Field(default=None)
    sub_run_id: Optional[str] = Field(default=None, index=True)
    status: str = Field(max_length=16)
    inputs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    outputs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    error: Optional[str] = Field(default=None, sa_column=Column(Text))
    span_id: Optional[str] = Field(default=None)
    started_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    finished_at: Optional[datetime] = Field(default=None, sa_column=Column(DateTime(timezone=True), nullable=True))
    duration_ms: Optional[float] = Field(default=None)
    tokens: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON, nullable=True))
    meta: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
