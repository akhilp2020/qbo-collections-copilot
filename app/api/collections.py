"""Collections API endpoints."""
from decimal import Decimal
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.collections.service import get_invoice_detail, get_invoices_with_scoring
from app.core.config import settings
from app.core.logging import get_logger
from app.db.crud import get_customer_aggregates
from app.db.session import get_db
from app.integrations.qbo.client import QBOClient
from app.integrations.qbo.oauth import OAuthError, get_or_create_default_tenant, get_valid_access_token
from app.storage import LocalFileStore

logger = get_logger(__name__)

router = APIRouter(prefix="/api/collections", tags=["collections"])

# Initialize PDF file store
PDF_CACHE_DIR = Path("/data/pdf_cache")
pdf_store = LocalFileStore(base_path=PDF_CACHE_DIR, ttl_minutes=settings.PDF_CACHE_TTL_MINUTES)


@router.get("/invoices")
def get_collections_invoices(
    overdue_only: bool = Query(False, description="Filter for overdue invoices only"),
    min_balance: float = Query(0, description="Minimum balance filter"),
    limit: int = Query(100, ge=1, le=1000, description="Number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    sort: str = Query("priority_desc", description="Sort order: priority_desc, due_date, balance"),
    db: Session = Depends(get_db),
) -> dict:
    """Get invoices for collections with priority scoring.

    Returns invoices with calculated priority scores and explanations.

    Query Parameters:
        overdue_only: Only return overdue invoices
        min_balance: Minimum balance to include
        limit: Maximum results (1-1000)
        offset: Pagination offset
        sort: Sort order (priority_desc, due_date, balance)

    Returns:
        JSON with invoices list and metadata
    """
    try:
        tenant = get_or_create_default_tenant(db)

        invoices = get_invoices_with_scoring(
            db=db,
            tenant_id=tenant.id,
            overdue_only=overdue_only,
            min_balance=Decimal(str(min_balance)),
            limit=limit,
            offset=offset,
            sort_by=sort,
        )

        return {"invoices": invoices, "count": len(invoices), "limit": limit, "offset": offset}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get invoices: {str(e)}")


@router.get("/customers")
def get_collections_customers(
    limit: int = Query(100, ge=1, le=1000, description="Number of results"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: Session = Depends(get_db),
) -> dict:
    """Get customers with aggregated AR data.

    Returns:
        JSON with customers list and metadata
    """
    try:
        tenant = get_or_create_default_tenant(db)

        customers = get_customer_aggregates(db=db, tenant_id=tenant.id, limit=limit, offset=offset)

        return {"customers": customers, "count": len(customers), "limit": limit, "offset": offset}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get customers: {str(e)}")


@router.get("/invoices/{qbo_invoice_id}")
def get_invoice_by_id(qbo_invoice_id: str, db: Session = Depends(get_db)) -> dict:
    """Get detailed information for a single invoice.

    Args:
        qbo_invoice_id: QuickBooks invoice ID

    Returns:
        Invoice detail with scoring, customer info, and PDF URL
    """
    try:
        tenant = get_or_create_default_tenant(db)

        invoice_detail = get_invoice_detail(db=db, tenant_id=tenant.id, qbo_invoice_id=qbo_invoice_id)

        if not invoice_detail:
            raise HTTPException(status_code=404, detail=f"Invoice {qbo_invoice_id} not found")

        return invoice_detail

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get invoice: {str(e)}")


@router.get("/invoices/{qbo_invoice_id}/pdf")
async def download_invoice_pdf(qbo_invoice_id: str, db: Session = Depends(get_db)) -> StreamingResponse:
    """Download invoice PDF from QuickBooks.

    This endpoint fetches the invoice PDF from QuickBooks and streams it to the client.
    Optional caching is supported via PDF_CACHE_TTL_MINUTES environment variable.

    Args:
        qbo_invoice_id: QuickBooks invoice ID

    Returns:
        PDF file stream

    Raises:
        404: Invoice not found in local cache or QBO
        401: Not connected to QuickBooks or auth failed
        502: QBO API error
    """
    try:
        tenant = get_or_create_default_tenant(db)

        # Verify invoice exists in our cache
        invoice_detail = get_invoice_detail(db=db, tenant_id=tenant.id, qbo_invoice_id=qbo_invoice_id)

        if not invoice_detail:
            raise HTTPException(status_code=404, detail=f"Invoice {qbo_invoice_id} not found")

        # Build cache key
        cache_key = f"{tenant.id}/{qbo_invoice_id}.pdf"

        # Check cache first
        cached_pdf = await pdf_store.retrieve(cache_key)
        if cached_pdf:
            logger.info(f"Serving cached PDF for invoice {qbo_invoice_id}")
            filename = f"Invoice_{invoice_detail.get('doc_number', qbo_invoice_id)}.pdf"
            return StreamingResponse(
                iter([cached_pdf]),
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )

        # Cache miss - fetch from QBO
        try:
            access_token, realm_id = await get_valid_access_token(db, tenant.id)
        except OAuthError as e:
            raise HTTPException(status_code=401, detail=f"Not connected to QuickBooks: {str(e)}")

        # Create QBO client and fetch PDF
        client = QBOClient(access_token=access_token, realm_id=realm_id)

        try:
            # Prime stream before creating StreamingResponse so HTTP errors
            # become clean API responses instead of task-group exceptions.
            pdf_stream = client.fetch_invoice_pdf(qbo_invoice_id)
            first_chunk = await anext(pdf_stream)

            # Collect PDF chunks for potential caching
            pdf_chunks = []

            async def stream_and_cache():
                """Stream PDF to client while optionally caching."""
                pdf_chunks.append(first_chunk)
                yield first_chunk

                async for chunk in pdf_stream:
                    pdf_chunks.append(chunk)
                    yield chunk

                # After streaming, cache if enabled
                if pdf_store.enabled and pdf_chunks:
                    pdf_data = b"".join(pdf_chunks)
                    await pdf_store.store(cache_key, pdf_data)

            filename = f"Invoice_{invoice_detail.get('doc_number', qbo_invoice_id)}.pdf"
            logger.info(f"Streaming PDF from QBO for invoice {qbo_invoice_id}")

            return StreamingResponse(
                stream_and_cache(),
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )

        except StopAsyncIteration:
            raise HTTPException(status_code=502, detail="QuickBooks returned empty PDF data")
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                raise HTTPException(status_code=404, detail=f"PDF not found in QuickBooks for invoice {qbo_invoice_id}")
            elif e.response.status_code == 401:
                raise HTTPException(status_code=401, detail="QuickBooks authentication failed")
            else:
                logger.error(f"QBO API error fetching PDF: {e}")
                raise HTTPException(status_code=502, detail=f"QuickBooks API error: {e.response.status_code}")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error downloading PDF: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to download PDF: {str(e)}")
