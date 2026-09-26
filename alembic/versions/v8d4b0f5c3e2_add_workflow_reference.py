"""Add the current direct subworkflow reference projection without changing history.

Revision ID: v8d4b0f5c3e2
Revises: u7c3a9e4b2d1
"""

import sqlalchemy as sa
from alembic import op

revision = "v8d4b0f5c3e2"
down_revision = "u7c3a9e4b2d1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add only the P4 direct-reference table."""
    op.create_table(
        "workflow_reference",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "workflow_id",
            sa.String(64),
            sa.ForeignKey("workflows.workflow_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("referenced_id", sa.String(64), nullable=False),
        sa.Column("referenced_version", sa.Integer(), nullable=False),
        sa.Column("node_key", sa.String(128), nullable=False),
        sa.UniqueConstraint("workflow_id", "referenced_id", "node_key", name="uq_workflow_reference_edge"),
    )
    op.create_index("ix_workflow_reference_workflow_id", "workflow_reference", ["workflow_id"])
    op.create_index("ix_workflow_reference_referenced_id", "workflow_reference", ["referenced_id"])


def downgrade() -> None:
    """Remove only the P4 projection table."""
    op.drop_index("ix_workflow_reference_referenced_id", table_name="workflow_reference")
    op.drop_index("ix_workflow_reference_workflow_id", table_name="workflow_reference")
    op.drop_table("workflow_reference")
