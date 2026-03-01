"""Add session_context table for copilot chat context.

Revision ID: 0005
Revises: 0004
Create Date: 2026-02-27 12:00:00.000000

"""
import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create session_context table."""
    op.create_table(
        "session_context",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False),
        sa.Column("last_selected_invoice_id", sa.String(255), nullable=True),
        sa.Column("last_selected_customer_id", sa.String(255), nullable=True),
        sa.Column("last_invoice_list_json", sa.Text(), nullable=True),
        sa.Column("last_artifact_type", sa.String(50), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    # Index for tenant lookups
    op.create_index("ix_session_context_tenant_id", "session_context", ["tenant_id"])


def downgrade() -> None:
    """Drop session_context table."""
    op.drop_index("ix_session_context_tenant_id", table_name="session_context")
    op.drop_table("session_context")
