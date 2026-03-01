"""Add invoice and customer cache tables

Revision ID: 0003
Revises: 0002
Create Date: 2026-02-26 00:00:00.000000

"""
import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create invoice_cache table
    op.create_table(
        "invoice_cache",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("qbo_invoice_id", sa.String(length=255), nullable=False),
        sa.Column("doc_number", sa.String(length=255), nullable=True),
        sa.Column("qbo_customer_id", sa.String(length=255), nullable=False),
        sa.Column("txn_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("total_amt", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("balance", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=10), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "qbo_invoice_id", name="uq_invoice_cache_tenant_qbo_id"),
    )
    op.create_index("ix_invoice_cache_tenant_customer", "invoice_cache", ["tenant_id", "qbo_customer_id"], unique=False)
    op.create_index("ix_invoice_cache_tenant_due_date", "invoice_cache", ["tenant_id", "due_date"], unique=False)

    # Create customer_cache table
    op.create_table(
        "customer_cache",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("tenant_id", sa.String(length=36), nullable=False),
        sa.Column("qbo_customer_id", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column("primary_email", sa.String(length=255), nullable=True),
        sa.Column("raw_json", sa.Text(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "qbo_customer_id", name="uq_customer_cache_tenant_qbo_id"),
    )
    op.create_index(
        "ix_customer_cache_tenant_display_name", "customer_cache", ["tenant_id", "display_name"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_customer_cache_tenant_display_name", table_name="customer_cache")
    op.drop_table("customer_cache")
    op.drop_index("ix_invoice_cache_tenant_due_date", table_name="invoice_cache")
    op.drop_index("ix_invoice_cache_tenant_customer", table_name="invoice_cache")
    op.drop_table("invoice_cache")
