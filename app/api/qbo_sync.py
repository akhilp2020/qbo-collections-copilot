"""QuickBooks sync endpoint."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.collections.service import sync_qbo_data
from app.core.logging import get_logger
from app.db.session import get_db, sync_metrics
from app.db.sync_lock import SyncLock, SyncLockError
from app.integrations.qbo.oauth import OAuthError, get_or_create_default_tenant

logger = get_logger(__name__)

router = APIRouter(prefix="/api/qbo", tags=["qbo-sync"])


@router.post("/sync")
async def sync_quickbooks_data(db: Session = Depends(get_db)) -> dict:
    """Sync invoices and customers from QuickBooks.

    Requires an active QBO connection.
    Prevents concurrent syncs for the same tenant.

    Returns:
        JSON with sync summary
    """
    try:
        # Get tenant
        tenant = get_or_create_default_tenant(db)

        # Acquire sync lock to prevent concurrent syncs
        try:
            with SyncLock(db, tenant.id):
                logger.info(f"Starting sync for tenant {tenant.id}")

                # Perform sync
                result = await sync_qbo_data(db, tenant.id)

                # Update metrics
                sync_metrics["total_runs"] += 1
                sync_metrics["last_status"] = "success"
                sync_metrics["last_run_at"] = datetime.utcnow().isoformat()
                sync_metrics["last_invoices_count"] = result.get("invoices_upserted", 0)
                sync_metrics["last_customers_count"] = result.get("customers_upserted", 0)

                logger.info(f"Sync completed for tenant {tenant.id}: {result}")
                return result

        except SyncLockError:
            logger.warning(f"Sync lock conflict for tenant {tenant.id}")
            raise HTTPException(
                status_code=409, detail="Sync already in progress for this tenant. Please wait and try again."
            )

    except HTTPException:
        raise
    except OAuthError as e:
        sync_metrics["last_status"] = "auth_error"
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Sync failed for tenant: {e}", exc_info=True)
        sync_metrics["last_status"] = "error"
        sync_metrics["qbo_errors_count"] = sync_metrics.get("qbo_errors_count", 0) + 1
        raise HTTPException(status_code=500, detail=f"Sync failed: {str(e)}")
