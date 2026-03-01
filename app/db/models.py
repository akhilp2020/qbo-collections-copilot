"""Database models."""
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def generate_uuid() -> str:
    """Generate a new UUID4 as string."""
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Base class for all models."""

    pass


class Tenant(Base):
    """Tenant model."""

    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    qbo_connections: Mapped[list["QBOConnection"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")
    settings: Mapped[list["Setting"]] = relationship(back_populates="tenant", cascade="all, delete-orphan")


class QBOConnection(Base):
    """QuickBooks Online connection model."""

    __tablename__ = "qbo_connections"
    __table_args__ = (Index("ix_qbo_connections_tenant_id", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False)
    realm_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    encrypted_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    encrypted_access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="qbo_connections")


class Setting(Base):
    """Settings model."""

    __tablename__ = "settings"
    __table_args__ = (Index("ix_settings_tenant_id", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False)
    json_blob: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="settings")


class OAuthState(Base):
    """OAuth state tracking for CSRF protection."""

    __tablename__ = "oauth_states"
    __table_args__ = (
        Index("ix_oauth_states_state", "state"),
        Index("ix_oauth_states_expires_at", "expires_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=True)
    state: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class InvoiceCache(Base):
    """Cached QuickBooks invoice data."""

    __tablename__ = "invoice_cache"
    __table_args__ = (
        UniqueConstraint("tenant_id", "qbo_invoice_id", name="uq_invoice_cache_tenant_qbo_id"),
        Index("ix_invoice_cache_tenant_customer", "tenant_id", "qbo_customer_id"),
        Index("ix_invoice_cache_tenant_due_date", "tenant_id", "due_date"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False)
    qbo_invoice_id: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_number: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    qbo_customer_id: Mapped[str] = mapped_column(String(255), nullable=False)
    txn_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    total_amt: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=2), nullable=False)
    balance: Mapped[Decimal] = mapped_column(Numeric(precision=18, scale=2), nullable=False)
    currency: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    raw_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class CustomerCache(Base):
    """Cached QuickBooks customer data."""

    __tablename__ = "customer_cache"
    __table_args__ = (
        UniqueConstraint("tenant_id", "qbo_customer_id", name="uq_customer_cache_tenant_qbo_id"),
        Index("ix_customer_cache_tenant_display_name", "tenant_id", "display_name"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False)
    qbo_customer_id: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    primary_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    raw_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SessionContext(Base):
    """Chat session context for copilot conversations."""

    __tablename__ = "session_context"
    __table_args__ = (Index("ix_session_context_tenant_id", "tenant_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False)
    last_selected_invoice_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_selected_customer_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_invoice_list_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_artifact_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TenantPlaybook(Base):
    """Tenant-specific LLM playbook/prompts for copilot."""

    __tablename__ = "tenant_playbook"
    __table_args__ = (Index("ix_tenant_playbook_tenant_id", "tenant_id", unique=True),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, unique=True)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    router_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    composer_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    tone_prefs_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
