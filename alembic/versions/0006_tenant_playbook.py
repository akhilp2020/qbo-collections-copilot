"""Add tenant_playbook table for LLM prompts.

Revision ID: 0006
Revises: 0005
Create Date: 2026-02-27

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create tenant_playbook table."""
    op.create_table(
        "tenant_playbook",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("tenant_id", sa.String(36), sa.ForeignKey("tenants.id"), nullable=False, unique=True),
        sa.Column("system_prompt", sa.Text(), nullable=False),
        sa.Column("router_prompt", sa.Text(), nullable=False),
        sa.Column("composer_prompt", sa.Text(), nullable=False),
        sa.Column("tone_prefs_json", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )

    op.create_index("ix_tenant_playbook_tenant_id", "tenant_playbook", ["tenant_id"], unique=True)


def downgrade() -> None:
    """Drop tenant_playbook table."""
    op.drop_index("ix_tenant_playbook_tenant_id", table_name="tenant_playbook")
    op.drop_table("tenant_playbook")
