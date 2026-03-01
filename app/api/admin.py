"""Admin endpoints for operational tasks."""
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import get_db
from app.integrations.qbo.oauth import get_or_create_default_tenant

logger = get_logger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.post("/sync/unlock")
def force_unlock_sync(db: Session = Depends(get_db)) -> dict:
    """Force unlock sync for tenant.

    This endpoint allows admins to manually release a stuck sync lock.
    Use this if a sync operation is stuck or crashed without releasing its lock.

    Protected by API_KEY middleware.

    Returns:
        JSON with unlock status
    """
    try:
        # Get tenant
        tenant = get_or_create_default_tenant(db)

        # Delete any sync locks for this tenant
        result = db.execute(
            text("DELETE FROM sync_locks WHERE tenant_id = :tenant_id"),
            {"tenant_id": tenant.id}
        )
        deleted = result.rowcount
        db.commit()

        logger.info(f"Force unlocked sync for tenant {tenant.id}, removed {deleted} lock(s)")

        return {
            "status": "unlocked",
            "tenant_id": tenant.id,
            "locks_removed": deleted,
        }

    except Exception as e:
        db.rollback()
        logger.error(f"Failed to force unlock sync: {e}", exc_info=True)
        raise
