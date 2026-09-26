"""Persistence models for workflow definitions (5-table redesign, spec-p1).

The three definition tables (workflows / workflow_nodes / workflow_edges) are
the structured source of truth for every DSL field; ``body`` on the parent
row and on-disk YAML are derived from the authoritative three-table definition. ``name`` on a node row stores
the node key; ``label`` stores the display name. ``condition`` on an edge row
holds the ConditionTree JSON. Legacy schema-1 rows were dropped with the
table rename (adjudicated: no production data, no migration path).
"""

from datetime import UTC, datetime
from typing import Any, Optional

from sqlalchemy import JSON, Column, DateTime, ForeignKey, String, Text, UniqueConstraint, text
from sqlmodel import Field, Relationship, SQLModel

from app.models.base import BaseModel


class WorkflowDefinitionAsset(BaseModel, table=True):
    """Workflow DSL document, fully columnized (definition truth).

    Attributes:
        workflow_id: Unique workflow identifier (PK), matches YAML filename stem.
        schema_version: DSL schema version, always "2" for new definitions.
        kind: Workflow kind ("task" | "chat").
        name: Human-readable workflow name.
        description: Human-readable description.
        status: Lifecycle status ("draft" | "published").
        entry_point: Key of the first node in the graph.
        inputs: Typed input contract (list of FieldDef dicts).
        outputs: Typed output contract (list of FieldDef dicts).
        features: FeaturesConfig dict (memory / streaming / timeout / networks).
        config: Static workflow-level constants.
        secrets: SecretRef dict keyed by secret name.
        state: Restricted global variables (StateVar dicts).
        ui_layout: Canvas layout metadata.
        max_cycles: Dispatch cycle cap per cycle.
        body: Rendered YAML mirror of the definition (runtime artifact).
        content_hash: sha256 hex of body; drives disk-vs-DB comparison.
        version: Monotonic version counter, bumped on each save.
        scope: Visibility scope ('user' by default).
        updated_at: Auto-updated timestamp on each modification.
    """

    __tablename__ = "workflows"  # pyright: ignore[reportAssignmentType]

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )

    workflow_id: str = Field(primary_key=True, max_length=64)
    schema_version: str = Field(default="2", max_length=8)
    kind: str = Field(default="task", max_length=8)
    name: str = Field(default="", max_length=128)
    description: str = Field(default="")
    status: str = Field(default="draft", max_length=16)
    entry_point: str = Field(max_length=128)
    version: int = Field(default=1)
    inputs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, server_default="[]")
    )
    outputs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, server_default="[]")
    )
    features: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    secrets: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    state: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    ui_layout: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}")
    )
    max_cycles: int = Field(default=25)
    body: Optional[str] = Field(default=None, sa_column=Column(Text))
    content_hash: str = Field(default="", max_length=64)
    scope: str = Field(default="user", max_length=16, index=True)
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(
            DateTime(timezone=True), nullable=False, server_default=text("now()"), onupdate=lambda: datetime.now(UTC)
        ),
    )

    nodes: list["WorkflowNodeAsset"] = Relationship(
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "lazy": "selectin"},
    )
    edges: list["WorkflowEdgeAsset"] = Relationship(
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "lazy": "selectin"},
    )


class WorkflowNodeAsset(SQLModel, table=True):
    """One row per node in a workflow definition.

    Attributes:
        id: Autoincrement primary key.
        workflow_id: FK to workflows (CASCADE on delete).
        name: Node key (matches NODE_KEY_RE, unique within a workflow).
        label: Human-readable display name (may be empty).
        type: Node type string (llm, http, python, assign, merge, etc.).
        config: Node-private static configuration.
        inputs: Node inputs in unified value syntax.
        outputs: Typed outputs contract (list of FieldDef dicts).
        is_answer: chat Answer outlet marker.
    """

    __tablename__ = "workflow_nodes"  # pyright: ignore[reportAssignmentType]

    id: Optional[int] = Field(default=None, primary_key=True)
    workflow_id: str = Field(
        sa_column=Column(
            String(64),
            ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    name: str = Field(max_length=128)
    label: str = Field(default="", max_length=128)
    type: str = Field(max_length=64)
    config: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    inputs: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False, server_default="{}"))
    outputs: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, server_default="[]")
    )
    is_answer: bool = Field(default=False)


class WorkflowEdgeAsset(SQLModel, table=True):
    """One row per edge in a workflow definition.

    Attributes:
        id: Autoincrement primary key.
        workflow_id: FK to workflows (CASCADE on delete).
        source: Source node key.
        target: Target node key or the literal "END".
        condition: ConditionTree dict for conditional edges, else NULL.
        label: Stable path_map key + canvas display label.
    """

    __tablename__ = "workflow_edges"  # pyright: ignore[reportAssignmentType]

    id: Optional[int] = Field(default=None, primary_key=True)
    workflow_id: str = Field(
        sa_column=Column(
            String(64),
            ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        )
    )
    source: str = Field(max_length=128)
    target: str = Field(max_length=128)
    condition: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON, nullable=True))
    label: Optional[str] = Field(default=None, max_length=128)


class WorkflowVersionAsset(SQLModel, table=True):
    """Immutable version snapshot of a rendered workflow body (TC-P1-06).

    Written once per successful save (version = parent version); there is no
    UPDATE path. UNIQUE(workflow_id, version).
    """

    __tablename__ = "workflow_version"  # pyright: ignore[reportAssignmentType]

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        sa_column=Column(DateTime(timezone=True), nullable=False, server_default=text("now()")),
    )
    __table_args__ = (UniqueConstraint("workflow_id", "version", name="uq_workflow_version_wf_ver"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    workflow_id: str = Field(sa_column=Column(String(64), nullable=False, index=True))
    version: int
    body_hash: str = Field(max_length=64)
    body: str = Field(sa_column=Column(Text, nullable=False))
    created_by: Optional[str] = Field(default=None)
    comment: Optional[str] = Field(default=None, max_length=512)


class WorkflowReferenceAsset(SQLModel, table=True):
    """Direct subworkflow pins projected from one current parent definition."""

    __tablename__ = "workflow_reference"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (UniqueConstraint("workflow_id", "referenced_id", "node_key", name="uq_workflow_reference_edge"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    workflow_id: str = Field(
        sa_column=Column(
            String(64), ForeignKey("workflows.workflow_id", ondelete="CASCADE"), nullable=False, index=True
        )
    )
    referenced_id: str = Field(sa_column=Column(String(64), nullable=False, index=True))
    referenced_version: int
    node_key: str = Field(max_length=128)
