"""Add sync_locks table for concurrent sync prevention.

Revision ID: 0004
Revises: 0003
Create Date: 2026-02-26 12:00:00.000000

"""
import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create sync_locks table."""
    op.create_table(
        "sync_locks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("lock_key", sa.String(255), nullable=False, unique=True),
        sa.Column("tenant_id", sa.String(36), nullable=False),
        sa.Column("acquired_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    # Index for cleanup query
    op.create_index("idx_sync_locks_expires_at", "sync_locks", ["expires_at"])


def downgrade() -> None:
    """Drop sync_locks table."""
    op.drop_index("idx_sync_locks_expires_at", table_name="sync_locks")
    op.drop_table("sync_locks")
