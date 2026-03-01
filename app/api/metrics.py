"""Metrics endpoint for observability."""
from fastapi import APIRouter

from app.core.circuit_breaker import qbo_circuit_breaker
from app.db.session import sync_metrics

router = APIRouter(tags=["metrics"])


@router.get("/metrics")
def get_metrics() -> dict:
    """Get application metrics.

    Returns lightweight metrics for monitoring:
    - Sync statistics
    - QBO circuit breaker status
    - PDF download counts

    Does not expose sensitive data.
    """
    return {
        "sync": {
            "total_runs": sync_metrics.get("total_runs", 0),
            "last_status": sync_metrics.get("last_status", "never_run"),
            "last_run_at": sync_metrics.get("last_run_at"),
            "last_invoices_count": sync_metrics.get("last_invoices_count", 0),
            "last_customers_count": sync_metrics.get("last_customers_count", 0),
        },
        "qbo_api": {
            "circuit_breaker": qbo_circuit_breaker.get_status(),
            "errors_count": sync_metrics.get("qbo_errors_count", 0),
        },
        "pdf": {
            "downloads_count": sync_metrics.get("pdf_downloads_count", 0),
            "cache_hits": sync_metrics.get("pdf_cache_hits", 0),
            "cache_misses": sync_metrics.get("pdf_cache_misses", 0),
        },
    }
