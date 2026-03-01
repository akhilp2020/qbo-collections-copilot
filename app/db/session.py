"""Database session management."""
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# Create engine
engine = create_engine(
    settings.DB_URL,
    connect_args={"check_same_thread": False} if settings.DB_URL.startswith("sqlite") else {},
    echo=False,
)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# In-memory metrics (lightweight for Milestone 5)
# For production, consider Redis or Prometheus
sync_metrics = {
    "total_runs": 0,
    "last_status": "never_run",
    "last_run_at": None,
    "last_invoices_count": 0,
    "last_customers_count": 0,
    "qbo_errors_count": 0,
    "pdf_downloads_count": 0,
    "pdf_cache_hits": 0,
    "pdf_cache_misses": 0,
}


def get_db() -> Session:
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
