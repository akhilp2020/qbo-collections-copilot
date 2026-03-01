"""CRUD operations for cache tables."""
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.db.models import CustomerCache, InvoiceCache, SessionContext, TenantPlaybook, generate_uuid


def upsert_invoice(
    db: Session,
    tenant_id: str,
    qbo_invoice_id: str,
    doc_number: Optional[str],
    qbo_customer_id: str,
    txn_date: date,
    due_date: Optional[date],
    total_amt: Decimal,
    balance: Decimal,
    currency: Optional[str],
    status: Optional[str],
    raw_json: Optional[dict] = None,
) -> InvoiceCache:
    """Upsert an invoice into the cache.

    Args:
        db: Database session
        tenant_id: Tenant ID
        qbo_invoice_id: QuickBooks invoice ID
        doc_number: Document number
        qbo_customer_id: QuickBooks customer ID
        txn_date: Transaction date
        due_date: Due date
        total_amt: Total amount
        balance: Balance remaining
        currency: Currency code
        status: Invoice status
        raw_json: Raw invoice JSON data

    Returns:
        InvoiceCache instance
    """
    # Try to find existing invoice
    invoice = (
        db.query(InvoiceCache)
        .filter(InvoiceCache.tenant_id == tenant_id, InvoiceCache.qbo_invoice_id == qbo_invoice_id)
        .first()
    )

    now = datetime.utcnow()

    if invoice:
        # Update existing
        invoice.doc_number = doc_number
        invoice.qbo_customer_id = qbo_customer_id
        invoice.txn_date = txn_date
        invoice.due_date = due_date
        invoice.total_amt = total_amt
        invoice.balance = balance
        invoice.currency = currency
        invoice.status = status
        invoice.raw_json = json.dumps(raw_json) if raw_json else None
        invoice.last_synced_at = now
    else:
        # Create new
        invoice = InvoiceCache(
            id=generate_uuid(),
            tenant_id=tenant_id,
            qbo_invoice_id=qbo_invoice_id,
            doc_number=doc_number,
            qbo_customer_id=qbo_customer_id,
            txn_date=txn_date,
            due_date=due_date,
            total_amt=total_amt,
            balance=balance,
            currency=currency,
            status=status,
            raw_json=json.dumps(raw_json) if raw_json else None,
            last_synced_at=now,
        )
        db.add(invoice)

    db.commit()
    db.refresh(invoice)
    return invoice


def upsert_customer(
    db: Session,
    tenant_id: str,
    qbo_customer_id: str,
    display_name: str,
    primary_email: Optional[str],
    raw_json: Optional[dict] = None,
) -> CustomerCache:
    """Upsert a customer into the cache.

    Args:
        db: Database session
        tenant_id: Tenant ID
        qbo_customer_id: QuickBooks customer ID
        display_name: Customer display name
        primary_email: Primary email address
        raw_json: Raw customer JSON data

    Returns:
        CustomerCache instance
    """
    # Try to find existing customer
    customer = (
        db.query(CustomerCache)
        .filter(CustomerCache.tenant_id == tenant_id, CustomerCache.qbo_customer_id == qbo_customer_id)
        .first()
    )

    now = datetime.utcnow()

    if customer:
        # Update existing
        customer.display_name = display_name
        customer.primary_email = primary_email
        customer.raw_json = json.dumps(raw_json) if raw_json else None
        customer.last_synced_at = now
    else:
        # Create new
        customer = CustomerCache(
            id=generate_uuid(),
            tenant_id=tenant_id,
            qbo_customer_id=qbo_customer_id,
            display_name=display_name,
            primary_email=primary_email,
            raw_json=json.dumps(raw_json) if raw_json else None,
            last_synced_at=now,
        )
        db.add(customer)

    db.commit()
    db.refresh(customer)
    return customer


def get_invoices_with_filters(
    db: Session,
    tenant_id: str,
    overdue_only: bool = False,
    min_balance: Decimal = Decimal("0"),
    limit: int = 100,
    offset: int = 0,
    sort_by: str = "due_date",
) -> list[InvoiceCache]:
    """Get invoices with filtering and sorting.

    Args:
        db: Database session
        tenant_id: Tenant ID
        overdue_only: Only return overdue invoices
        min_balance: Minimum balance filter
        limit: Maximum number of results
        offset: Offset for pagination
        sort_by: Sort field (due_date, balance, priority_desc)

    Returns:
        List of InvoiceCache instances
    """
    query = db.query(InvoiceCache).filter(InvoiceCache.tenant_id == tenant_id, InvoiceCache.balance >= min_balance)

    # Apply overdue filter
    if overdue_only:
        today = date.today()
        query = query.filter(InvoiceCache.due_date.isnot(None), InvoiceCache.due_date < today)

    # Apply sorting
    if sort_by == "balance":
        query = query.order_by(desc(InvoiceCache.balance))
    elif sort_by == "priority_desc":
        # For now, sort by a combination of overdue days and balance
        # Actual priority will be calculated in the service layer
        query = query.order_by(InvoiceCache.due_date.asc().nullslast(), desc(InvoiceCache.balance))
    else:  # due_date
        query = query.order_by(InvoiceCache.due_date.asc().nullslast())

    return query.limit(limit).offset(offset).all()


def get_customer_aggregates(db: Session, tenant_id: str, limit: int = 100, offset: int = 0) -> list[dict]:
    """Get customers with aggregated invoice data.

    Args:
        db: Database session
        tenant_id: Tenant ID
        limit: Maximum number of results
        offset: Offset for pagination

    Returns:
        List of dictionaries with customer and aggregate data
    """
    # Query customers with aggregated invoice data
    results = (
        db.query(
            CustomerCache,
            func.sum(InvoiceCache.balance).label("total_open_balance"),
            func.count(InvoiceCache.id).label("open_invoice_count"),
            func.min(InvoiceCache.due_date).label("earliest_due_date"),
        )
        .outerjoin(
            InvoiceCache,
            (InvoiceCache.tenant_id == CustomerCache.tenant_id)
            & (InvoiceCache.qbo_customer_id == CustomerCache.qbo_customer_id),
        )
        .filter(CustomerCache.tenant_id == tenant_id)
        .group_by(CustomerCache.id)
        .limit(limit)
        .offset(offset)
        .all()
    )

    # Convert to dictionaries
    customers_with_aggregates = []
    today = date.today()

    for customer, total_balance, invoice_count, earliest_due in results:
        # Calculate worst days past due
        worst_days_past_due = None
        if earliest_due and earliest_due < today:
            worst_days_past_due = (today - earliest_due).days

        customers_with_aggregates.append(
            {
                "qbo_customer_id": customer.qbo_customer_id,
                "display_name": customer.display_name,
                "primary_email": customer.primary_email,
                "total_open_balance": float(total_balance or 0),
                "open_invoice_count": invoice_count or 0,
                "worst_days_past_due": worst_days_past_due,
            }
        )

    return customers_with_aggregates


def get_or_create_session_context(db: Session, session_id: str, tenant_id: str) -> SessionContext:
    """Get existing session context or create a new one.

    Args:
        db: Database session
        session_id: Session UUID
        tenant_id: Tenant ID

    Returns:
        SessionContext instance
    """
    # Try to find existing session
    session = db.query(SessionContext).filter(SessionContext.id == session_id).first()

    if session:
        return session

    # Create new session
    now = datetime.utcnow()
    session = SessionContext(
        id=session_id,
        tenant_id=tenant_id,
        last_selected_invoice_id=None,
        last_selected_customer_id=None,
        last_invoice_list_json=None,
        last_artifact_type=None,
        updated_at=now,
        created_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def update_session_context(
    db: Session,
    session_id: str,
    last_selected_invoice_id: Optional[str] = None,
    last_selected_customer_id: Optional[str] = None,
    last_invoice_list_json: Optional[str] = None,
    last_artifact_type: Optional[str] = None,
) -> SessionContext:
    """Update session context with new values.

    Only updates fields that are explicitly provided (not None).

    Args:
        db: Database session
        session_id: Session UUID
        last_selected_invoice_id: Last selected invoice ID
        last_selected_customer_id: Last selected customer ID
        last_invoice_list_json: JSON array of last invoice list
        last_artifact_type: Type of last artifact shown

    Returns:
        Updated SessionContext instance

    Raises:
        ValueError: If session not found
    """
    session = db.query(SessionContext).filter(SessionContext.id == session_id).first()

    if not session:
        raise ValueError(f"Session {session_id} not found")

    # Update only provided fields
    if last_selected_invoice_id is not None:
        session.last_selected_invoice_id = last_selected_invoice_id

    if last_selected_customer_id is not None:
        session.last_selected_customer_id = last_selected_customer_id

    if last_invoice_list_json is not None:
        session.last_invoice_list_json = last_invoice_list_json

    if last_artifact_type is not None:
        session.last_artifact_type = last_artifact_type

    session.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(session)
    return session


def get_default_playbook_prompts() -> dict[str, str]:
    """Get default playbook prompts.

    Returns:
        Dict with default system, router, and composer prompts
    """
    from app.copilot.composer_llm import get_default_composer_prompt
    from app.copilot.router_llm import get_default_router_prompt

    return {
        "system_prompt": "You are a helpful AR collections copilot assistant.",
        "router_prompt": get_default_router_prompt(),
        "composer_prompt": get_default_composer_prompt(),
        "tone_prefs_json": json.dumps(
            {
                "friendly_max_days": 7,
                "firm_max_days": 30,
                "final_min_days": 31,
            }
        ),
    }


def get_or_create_playbook(db: Session, tenant_id: str) -> TenantPlaybook:
    """Get existing playbook or create with defaults.

    Args:
        db: Database session
        tenant_id: Tenant ID

    Returns:
        TenantPlaybook instance
    """
    # Try to find existing playbook
    playbook = db.query(TenantPlaybook).filter(TenantPlaybook.tenant_id == tenant_id).first()

    if playbook:
        return playbook

    # Create new playbook with defaults
    defaults = get_default_playbook_prompts()
    now = datetime.utcnow()

    playbook = TenantPlaybook(
        id=generate_uuid(),
        tenant_id=tenant_id,
        system_prompt=defaults["system_prompt"],
        router_prompt=defaults["router_prompt"],
        composer_prompt=defaults["composer_prompt"],
        tone_prefs_json=defaults["tone_prefs_json"],
        updated_at=now,
        created_at=now,
    )
    db.add(playbook)
    db.commit()
    db.refresh(playbook)
    return playbook


def update_playbook(
    db: Session,
    tenant_id: str,
    system_prompt: Optional[str] = None,
    router_prompt: Optional[str] = None,
    composer_prompt: Optional[str] = None,
    tone_prefs_json: Optional[str] = None,
) -> TenantPlaybook:
    """Update playbook with new values.

    Only updates fields that are explicitly provided (not None).

    Args:
        db: Database session
        tenant_id: Tenant ID
        system_prompt: System prompt text
        router_prompt: Router prompt text
        composer_prompt: Composer prompt text
        tone_prefs_json: Tone preferences JSON string

    Returns:
        Updated TenantPlaybook instance

    Raises:
        ValueError: If playbook not found
    """
    playbook = db.query(TenantPlaybook).filter(TenantPlaybook.tenant_id == tenant_id).first()

    if not playbook:
        raise ValueError(f"Playbook for tenant {tenant_id} not found")

    # Update only provided fields
    if system_prompt is not None:
        playbook.system_prompt = system_prompt

    if router_prompt is not None:
        playbook.router_prompt = router_prompt

    if composer_prompt is not None:
        playbook.composer_prompt = composer_prompt

    if tone_prefs_json is not None:
        playbook.tone_prefs_json = tone_prefs_json

    playbook.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(playbook)
    return playbook
