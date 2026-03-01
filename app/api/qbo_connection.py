"""QuickBooks connection management endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.integrations.qbo.oauth import disconnect as oauth_disconnect
from app.integrations.qbo.oauth import get_connection_status, get_or_create_default_tenant

router = APIRouter(prefix="/api/qbo", tags=["qbo-connection"])


@router.get("/connection")
def get_connection(db: Session = Depends(get_db)) -> dict:
    """Get QuickBooks connection status.

    Returns current connection status including realm ID and token expiry.

    Returns:
        JSON with connection status
    """
    try:
        # Get or create default tenant
        tenant = get_or_create_default_tenant(db)

        # Get connection status
        status = get_connection_status(db, tenant.id)

        if not status:
            return {"connected": False, "realm_id": None, "expires_at": None, "last_connected_at": None}

        return status

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get connection status: {str(e)}")


@router.post("/disconnect")
def disconnect_qbo(db: Session = Depends(get_db)) -> dict:
    """Disconnect QuickBooks connection.

    Clears stored tokens and realm ID.

    Returns:
        JSON with disconnection status
    """
    try:
        # Get or create default tenant
        tenant = get_or_create_default_tenant(db)

        # Disconnect
        disconnected = oauth_disconnect(db, tenant.id)

        if not disconnected:
            return {"status": "not_connected", "message": "No active connection found"}

        return {"status": "disconnected"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to disconnect: {str(e)}")
