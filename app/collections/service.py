"""Collections service for sync and scoring."""
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.collections.scoring import calculate_priority_score
from app.core.config import settings
from app.core.logging import get_logger
from app.db.crud import get_customer_aggregates, get_invoices_with_filters, upsert_customer, upsert_invoice
from app.db.models import CustomerCache, InvoiceCache
from app.integrations.qbo.client import QBOClient
from app.integrations.qbo.oauth import get_valid_access_token

logger = get_logger(__name__)


async def sync_qbo_data(db: Session, tenant_id: str) -> dict:
    """Sync invoices and customers from QuickBooks.

    Args:
        db: Database session
        tenant_id: Tenant ID

    Returns:
        Dictionary with sync summary

    Raises:
        OAuthError: If no connection or sync fails
    """
    # Get valid access token (will refresh if needed)
    access_token, realm_id = await get_valid_access_token(db, tenant_id)

    # Create QBO client
    client = QBOClient(access_token=access_token, realm_id=realm_id)

    # Fetch open invoices
    logger.info(f"Fetching open invoices for tenant {tenant_id}")
    invoices = await client.query_invoices_open()

    # Extract unique customer IDs
    customer_ids = list({inv.get("CustomerRef", {}).get("value") for inv in invoices if inv.get("CustomerRef")})

    # Fetch customers
    logger.info(f"Fetching {len(customer_ids)} customers for tenant {tenant_id}")
    customers = await client.get_customers_by_ids(customer_ids)

    # Upsert customers
    customers_upserted = 0
    for customer_id, customer_data in customers.items():
        try:
            upsert_customer(
                db=db,
                tenant_id=tenant_id,
                qbo_customer_id=customer_id,
                display_name=customer_data.get("DisplayName", ""),
                primary_email=customer_data.get("PrimaryEmailAddr", {}).get("Address"),
                raw_json=customer_data,
            )
            customers_upserted += 1
        except Exception as e:
            logger.error(f"Failed to upsert customer {customer_id}: {e}")

    # Upsert invoices
    invoices_upserted = 0
    for invoice_data in invoices:
        try:
            # Parse invoice data
            qbo_invoice_id = invoice_data.get("Id")
            doc_number = invoice_data.get("DocNumber")
            customer_ref = invoice_data.get("CustomerRef", {})
            qbo_customer_id = customer_ref.get("value")

            # Parse dates
            txn_date_str = invoice_data.get("TxnDate")
            due_date_str = invoice_data.get("DueDate")

            txn_date = datetime.strptime(txn_date_str, "%Y-%m-%d").date() if txn_date_str else date.today()
            due_date = datetime.strptime(due_date_str, "%Y-%m-%d").date() if due_date_str else None

            # Parse amounts
            total_amt = Decimal(str(invoice_data.get("TotalAmt", "0")))
            balance = Decimal(str(invoice_data.get("Balance", "0")))

            currency = invoice_data.get("CurrencyRef", {}).get("value")
            status = invoice_data.get("EmailStatus")

            upsert_invoice(
                db=db,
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
                raw_json=invoice_data,
            )
            invoices_upserted += 1
        except Exception as e:
            logger.error(f"Failed to upsert invoice {invoice_data.get('Id')}: {e}")

    synced_at = datetime.utcnow().isoformat()

    logger.info(f"Sync complete: {invoices_upserted} invoices, {customers_upserted} customers")

    return {
        "status": "synced",
        "invoices_upserted": invoices_upserted,
        "customers_upserted": customers_upserted,
        "synced_at": synced_at,
    }


def get_invoices_with_scoring(
    db: Session,
    tenant_id: str,
    overdue_only: bool = False,
    min_balance: Decimal = Decimal("0"),
    limit: int = 100,
    offset: int = 0,
    sort_by: str = "priority_desc",
) -> list[dict]:
    """Get invoices with priority scoring.

    Args:
        db: Database session
        tenant_id: Tenant ID
        overdue_only: Filter for overdue only
        min_balance: Minimum balance filter
        limit: Result limit
        offset: Result offset
        sort_by: Sort order

    Returns:
        List of invoice dictionaries with scores
    """
    # Get customer aggregates for scoring
    customer_aggregates_list = get_customer_aggregates(db, tenant_id, limit=10000, offset=0)
    customer_aggregates = {ca["qbo_customer_id"]: ca for ca in customer_aggregates_list}

    # Get invoices
    invoices = get_invoices_with_filters(
        db=db,
        tenant_id=tenant_id,
        overdue_only=overdue_only,
        min_balance=min_balance,
        limit=limit if sort_by != "priority_desc" else 1000,  # Fetch more for priority sorting
        offset=offset if sort_by != "priority_desc" else 0,
        sort_by="due_date" if sort_by == "priority_desc" else sort_by,
    )

    today = date.today()
    invoice_dicts = []

    for invoice in invoices:
        # Get customer aggregates
        customer_agg = customer_aggregates.get(invoice.qbo_customer_id, {})
        total_customer_balance = Decimal(str(customer_agg.get("total_open_balance", 0)))
        invoice_count = customer_agg.get("open_invoice_count", 1)

        # Calculate priority score
        priority_result = calculate_priority_score(
            invoice_balance=invoice.balance,
            txn_date=invoice.txn_date,
            due_date=invoice.due_date,
            today=today,
            open_invoice_count_for_customer=invoice_count,
            total_open_balance_for_customer=total_customer_balance,
        )

        # Calculate days past due
        days_past_due = 0
        if invoice.due_date:
            days_past_due = max(0, (today - invoice.due_date).days)

        invoice_dict = {
            "invoice_id": invoice.qbo_invoice_id,
            "doc_number": invoice.doc_number,
            "customer_id": invoice.qbo_customer_id,
            "customer_name": customer_agg.get("display_name", ""),
            "txn_date": invoice.txn_date.isoformat(),
            "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
            "total_amt": float(invoice.total_amt),
            "balance": float(invoice.balance),
            "currency": invoice.currency,
            "days_past_due": days_past_due,
            "priority_score": priority_result.score,
            "priority_bucket": priority_result.bucket.value,
            "score_reasons": priority_result.reasons,
            "last_synced_at": invoice.last_synced_at.isoformat(),
        }
        invoice_dicts.append(invoice_dict)

    # Sort by priority if requested
    if sort_by == "priority_desc":
        invoice_dicts.sort(key=lambda x: x["priority_score"], reverse=True)
        # Apply pagination after sorting
        invoice_dicts = invoice_dicts[offset : offset + limit]

    return invoice_dicts


def get_invoice_detail(db: Session, tenant_id: str, qbo_invoice_id: str) -> Optional[dict]:
    """Get detailed information for a single invoice.

    Args:
        db: Database session
        tenant_id: Tenant ID
        qbo_invoice_id: QuickBooks invoice ID

    Returns:
        Invoice detail dictionary with scoring and metadata, or None if not found
    """
    # Query invoice from cache
    invoice = (
        db.query(InvoiceCache)
        .filter(InvoiceCache.tenant_id == tenant_id, InvoiceCache.qbo_invoice_id == qbo_invoice_id)
        .first()
    )

    if not invoice:
        return None

    # Get customer data
    customer = (
        db.query(CustomerCache)
        .filter(CustomerCache.tenant_id == tenant_id, CustomerCache.qbo_customer_id == invoice.qbo_customer_id)
        .first()
    )

    # Get customer aggregates for scoring
    customer_aggregates_list = get_customer_aggregates(db, tenant_id, limit=10000, offset=0)
    customer_aggregates = {ca["qbo_customer_id"]: ca for ca in customer_aggregates_list}

    customer_agg = customer_aggregates.get(invoice.qbo_customer_id, {})
    total_customer_balance = Decimal(str(customer_agg.get("total_open_balance", 0)))
    invoice_count = customer_agg.get("open_invoice_count", 1)

    # Calculate priority score
    today = date.today()
    priority_result = calculate_priority_score(
        invoice_balance=invoice.balance,
        txn_date=invoice.txn_date,
        due_date=invoice.due_date,
        today=today,
        open_invoice_count_for_customer=invoice_count,
        total_open_balance_for_customer=total_customer_balance,
    )

    # Calculate days past due
    days_past_due = 0
    if invoice.due_date:
        days_past_due = max(0, (today - invoice.due_date).days)

    # Build QBO deeplink URL
    qbo_base_url = (
        "https://app.qbo.intuit.com" if settings.INTUIT_ENV == "production" else "https://app.sandbox.qbo.intuit.com"
    )
    qbo_deeplink_url = f"{qbo_base_url}/app/invoice?txnId={qbo_invoice_id}"

    # Build detail response
    detail = {
        "qbo_invoice_id": invoice.qbo_invoice_id,
        "doc_number": invoice.doc_number,
        "customer_id": invoice.qbo_customer_id,
        "customer_name": customer.display_name if customer else "",
        "customer_email": customer.primary_email if customer else None,
        "txn_date": invoice.txn_date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total_amt": float(invoice.total_amt),
        "balance": float(invoice.balance),
        "currency": invoice.currency,
        "days_past_due": days_past_due,
        "priority_score": priority_result.score,
        "priority_bucket": priority_result.bucket.value,
        "score_reasons": priority_result.reasons,
        "qbo_deeplink_url": qbo_deeplink_url,
        "pdf_download_url": f"/api/collections/invoices/{qbo_invoice_id}/pdf",
        "last_synced_at": invoice.last_synced_at.isoformat(),
    }

    return detail
