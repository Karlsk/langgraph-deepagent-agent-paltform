"""Workflow 5-table redesign.

Renames the definition tables with full DSL columns, swaps in the audit
tables workflow_runs / workflow_node_runs and adds workflow_version.

DESTRUCTIVE (adjudicated: no production data exists): legacy
workflow_definition / workflow_node / workflow_edge rows are dropped with
their tables rather than migrated; schema-1 definitions have no automatic
conversion path and are recreated by hand (spec-p1 TC-P1-04). Existing
workflow_run history rows are dropped as well. The downgrade recreates the
legacy schema slice (tables only, without data).

Revision ID: r5a8c2e9d4f1
Revises: q2e5f7g9h3i4
Create Date: 2026-09-21 12:00:00.000000
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "r5a8c2e9d4f1"
down_revision: Union[str, None] = "q2e5f7g9h3i4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Swap the legacy workflow schema for the 5-table redesign."""
    op.drop_index("ix_workflow_edge_workflow_id", table_name="workflow_edge")
    op.drop_table("workflow_edge")
    op.drop_index("ix_workflow_node_workflow_id", table_name="workflow_node")
    op.drop_table("workflow_node")
    op.drop_index("ix_workflow_definition_scope", table_name="workflow_definition")
    op.drop_table("workflow_definition")

    op.create_table(
        "workflows",
        sa.Column("workflow_id", sa.String(64), primary_key=True),
        sa.Column("schema_version", sa.String(8), nullable=False, server_default="2"),
        sa.Column("kind", sa.String(8), nullable=False, server_default="task"),
        sa.Column("name", sa.String(128), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("entry_point", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("inputs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("outputs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("features", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("secrets", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("state", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("ui_layout", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("max_cycles", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("scope", sa.String(16), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_workflows_scope", "workflows", ["scope"])

    op.create_table(
        "workflow_nodes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workflow_id",
            sa.String(64),
            sa.ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("label", sa.String(128), nullable=False, server_default=""),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("inputs", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("outputs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("is_answer", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_workflow_nodes_workflow_id", "workflow_nodes", ["workflow_id"])

    op.create_table(
        "workflow_edges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workflow_id",
            sa.String(64),
            sa.ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(128), nullable=False),
        sa.Column("target", sa.String(128), nullable=False),
        sa.Column("condition", sa.JSON(), nullable=True),
        sa.Column("label", sa.String(128), nullable=True),
    )
    op.create_index("ix_workflow_edges_workflow_id", "workflow_edges", ["workflow_id"])

    op.drop_index("ix_workflow_run_created_at", table_name="workflow_run")
    op.drop_index("ix_workflow_run_run_id", table_name="workflow_run")
    op.drop_index("ix_workflow_run_workflow_id", table_name="workflow_run")
    op.drop_table("workflow_run")

    op.create_table(
        "workflow_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workflow_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("input_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("execution_logs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("node_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("root_run_id", sa.String(), nullable=True),
        sa.Column("parent_run_id", sa.String(), nullable=True),
        sa.Column("parent_node_key", sa.String(128), nullable=True),
        sa.Column("session_id", sa.String(), nullable=True),
        sa.Column("trace_id", sa.String(), nullable=True),
        sa.Column("workflow_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("kind", sa.String(8), nullable=False, server_default="task"),
        sa.Column("mode", sa.String(16), nullable=False, server_default="release"),
        sa.Column("trigger", sa.String(16), nullable=False, server_default="api"),
        sa.Column("definition_snapshot", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_workflow_runs_workflow_id", "workflow_runs", ["workflow_id"])
    op.create_index("ix_workflow_runs_run_id", "workflow_runs", ["run_id"], unique=True)
    op.create_index("ix_workflow_runs_created_at", "workflow_runs", ["created_at"])
    op.create_index("ix_workflow_runs_root_run_id", "workflow_runs", ["root_run_id"])
    op.create_index("ix_workflow_runs_session_id", "workflow_runs", ["session_id"])

    op.create_table(
        "workflow_node_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "run_id",
            sa.String(),
            sa.ForeignKey("workflow_runs.run_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("node_key", sa.String(128), nullable=False),
        sa.Column("node_type", sa.String(64), nullable=False),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("iteration_index", sa.Integer(), nullable=True),
        sa.Column("sub_run_id", sa.String(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("inputs", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("outputs", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("span_id", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_ms", sa.Float(), nullable=True),
        sa.Column("tokens", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_workflow_node_runs_run_id", "workflow_node_runs", ["run_id"])
    op.create_index("ix_workflow_node_runs_sub_run_id", "workflow_node_runs", ["sub_run_id"])

    op.create_table(
        "workflow_version",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workflow_id", sa.String(64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("body_hash", sa.String(64), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("comment", sa.String(512), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("workflow_id", "version", name="uq_workflow_version_wf_ver"),
    )
    op.create_index("ix_workflow_version_workflow_id", "workflow_version", ["workflow_id"])


def downgrade() -> None:
    """Recreate the legacy workflow schema slice (tables only, data is lost)."""
    op.drop_index("ix_workflow_version_workflow_id", table_name="workflow_version")
    op.drop_table("workflow_version")

    op.drop_index("ix_workflow_node_runs_sub_run_id", table_name="workflow_node_runs")
    op.drop_index("ix_workflow_node_runs_run_id", table_name="workflow_node_runs")
    op.drop_table("workflow_node_runs")

    op.drop_index("ix_workflow_runs_session_id", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_root_run_id", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_created_at", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_run_id", table_name="workflow_runs")
    op.drop_index("ix_workflow_runs_workflow_id", table_name="workflow_runs")
    op.drop_table("workflow_runs")

    op.create_table(
        "workflow_run",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workflow_id", sa.String(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("input_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("output_data", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("execution_logs", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("duration_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("node_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_workflow_run_workflow_id", "workflow_run", ["workflow_id"])
    op.create_index("ix_workflow_run_run_id", "workflow_run", ["run_id"], unique=True)
    op.create_index("ix_workflow_run_created_at", "workflow_run", ["created_at"])

    op.drop_index("ix_workflow_edges_workflow_id", table_name="workflow_edges")
    op.drop_table("workflow_edges")
    op.drop_index("ix_workflow_nodes_workflow_id", table_name="workflow_nodes")
    op.drop_table("workflow_nodes")
    op.drop_index("ix_workflows_scope", table_name="workflows")
    op.drop_table("workflows")

    op.create_table(
        "workflow_definition",
        sa.Column("workflow_id", sa.String(64), primary_key=True),
        sa.Column("description", sa.String(), nullable=False, server_default=""),
        sa.Column("entry_point", sa.String(), nullable=False),
        sa.Column("allow_private_networks", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("scope", sa.String(16), nullable=False, server_default="user"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_workflow_definition_scope", "workflow_definition", ["scope"])

    op.create_table(
        "workflow_node",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workflow_id",
            sa.String(64),
            sa.ForeignKey("workflow_definition.workflow_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("type", sa.String(64), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("state_keys", sa.JSON(), nullable=True),
    )
    op.create_index("ix_workflow_node_workflow_id", "workflow_node", ["workflow_id"])

    op.create_table(
        "workflow_edge",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workflow_id",
            sa.String(64),
            sa.ForeignKey("workflow_definition.workflow_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(128), nullable=False),
        sa.Column("target", sa.String(128), nullable=False),
        sa.Column("condition", sa.String(512), nullable=True),
    )
    op.create_index("ix_workflow_edge_workflow_id", "workflow_edge", ["workflow_id"])
