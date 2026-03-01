"""Status endpoint for UI to check system state."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_runtime_llm_config
from app.db.models import QBOConnection
from app.db.session import get_db, sync_metrics
from app.integrations.qbo.oauth import get_or_create_default_tenant

router = APIRouter(prefix="/api", tags=["status"])


@router.get("/status")
def get_system_status(db: Session = Depends(get_db)) -> dict:
    """Get system status for UI display.

    Returns connection state, sync status, and LLM configuration.

    Returns:
        JSON with system status
    """
    try:
        # Get tenant
        tenant = get_or_create_default_tenant(db)

        # Get QBO connection status
        qbo_conn = db.query(QBOConnection).filter(QBOConnection.tenant_id == tenant.id).first()
        qbo_connected = bool(qbo_conn and qbo_conn.realm_id and qbo_conn.encrypted_refresh_token)

        llm_cfg = get_runtime_llm_config()
        llm_provider = str(llm_cfg["provider"])
        llm_enabled = bool(llm_cfg["enabled"])
        llm_reason = str(llm_cfg["reason"])
        openai_model = str(llm_cfg["model"])

        return {
            "qbo": {
                "connected": qbo_connected,
                "realm_id": qbo_conn.realm_id if qbo_connected else None,
                "expires_at": qbo_conn.token_expiry.isoformat() if qbo_connected and qbo_conn.token_expiry else None,
            },
            "sync": {
                "last_run_at": sync_metrics.get("last_run_at"),
                "last_status": sync_metrics.get("last_status", "never"),
                "last_invoices_count": sync_metrics.get("last_invoices_count", 0),
                "last_customers_count": sync_metrics.get("last_customers_count", 0),
            },
            "llm": {
                "enabled": llm_enabled,
                "provider": llm_provider,
            },
            # Top-level LLM diagnostics for Milestone final polish debugging.
            "llm_provider": llm_provider,
            "llm_enabled": llm_enabled,
            "openai_model": openai_model if llm_provider == "openai" else None,
            "reason": llm_reason,
            "allow_ui_toggle": True,
        }

    except Exception as e:
        return {
            "qbo": {"connected": False, "realm_id": None, "expires_at": None},
            "sync": {"last_run_at": None, "last_status": "error", "last_invoices_count": 0, "last_customers_count": 0},
            "llm": {"enabled": False, "provider": "none"},
            "llm_provider": "none",
            "llm_enabled": False,
            "openai_model": None,
            "reason": "disabled",
            "allow_ui_toggle": True,
            "error": str(e),
        }
