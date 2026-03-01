"""Sync lock mechanism to prevent concurrent syncs."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.logging import get_logger

logger = get_logger(__name__)


class SyncLock:
    """Database-based sync lock to prevent concurrent syncs for same tenant."""

    def __init__(self, db: Session, tenant_id: str, lock_timeout_minutes: int = 30):
        """Initialize sync lock.

        Args:
            db: Database session
            tenant_id: Tenant ID to lock
            lock_timeout_minutes: Auto-release lock after this many minutes
        """
        self.db = db
        self.tenant_id = tenant_id
        self.lock_timeout_minutes = lock_timeout_minutes
        self.lock_key = f"sync_{tenant_id}"
        self._acquired = False

    def acquire(self) -> bool:
        """Attempt to acquire lock.

        Returns:
            True if lock acquired, False if already locked
        """
        try:
            self._ensure_lock_table()

            # Clean up stale locks first
            self._cleanup_stale_locks()

            # Try to insert lock record
            # Using raw SQL for portability (works with SQLite and PostgreSQL)
            self.db.execute(
                text(
                    """
                    INSERT INTO sync_locks (id, lock_key, tenant_id, acquired_at, expires_at)
                    VALUES (:id, :lock_key, :tenant_id, :acquired_at, :expires_at)
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "lock_key": self.lock_key,
                    "tenant_id": self.tenant_id,
                    "acquired_at": datetime.utcnow(),
                    "expires_at": datetime.utcnow() + timedelta(minutes=self.lock_timeout_minutes),
                },
            )
            self.db.commit()
            self._acquired = True
            logger.info(f"Acquired sync lock for tenant {self.tenant_id}")
            return True

        except Exception as e:
            # Lock already exists (unique constraint violation)
            self.db.rollback()
            logger.warning(f"Failed to acquire sync lock for tenant {self.tenant_id}: {e}")
            return False

    def _ensure_lock_table(self) -> None:
        """Ensure sync lock table exists for this database."""
        try:
            self.db.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS sync_locks (
                        id TEXT PRIMARY KEY,
                        lock_key TEXT NOT NULL UNIQUE,
                        tenant_id TEXT NOT NULL,
                        acquired_at TIMESTAMP NOT NULL,
                        expires_at TIMESTAMP NOT NULL,
                        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            )
            self.db.execute(text("CREATE INDEX IF NOT EXISTS ix_sync_locks_tenant_id ON sync_locks (tenant_id)"))
            self.db.execute(text("CREATE INDEX IF NOT EXISTS ix_sync_locks_expires_at ON sync_locks (expires_at)"))
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to ensure sync lock table: {e}")
            raise

    def release(self) -> None:
        """Release the lock."""
        if not self._acquired:
            return

        try:
            self.db.execute(text("DELETE FROM sync_locks WHERE lock_key = :lock_key"), {"lock_key": self.lock_key})
            self.db.commit()
            self._acquired = False
            logger.info(f"Released sync lock for tenant {self.tenant_id}")
        except Exception as e:
            logger.error(f"Failed to release sync lock for tenant {self.tenant_id}: {e}")
            self.db.rollback()

    def _cleanup_stale_locks(self) -> None:
        """Remove expired locks."""
        try:
            result = self.db.execute(text("DELETE FROM sync_locks WHERE expires_at < :now"), {"now": datetime.utcnow()})
            deleted = result.rowcount
            if deleted > 0:
                self.db.commit()
                logger.info(f"Cleaned up {deleted} stale sync locks")
        except Exception as e:
            logger.error(f"Failed to cleanup stale locks: {e}")
            self.db.rollback()

    def __enter__(self):
        """Context manager entry."""
        if not self.acquire():
            raise SyncLockError(f"Sync already in progress for tenant {self.tenant_id}")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.release()


class SyncLockError(Exception):
    """Raised when sync lock cannot be acquired."""

    pass
