"""Tests for sync locking mechanism."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.models import Base
from app.db.sync_lock import SyncLock, SyncLockError


@pytest.fixture
def db_session():
    """Create a test database session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    # Create sync_locks table manually for test
    with engine.connect() as conn:
        conn.execute(
            text(
                """
            CREATE TABLE IF NOT EXISTS sync_locks (
                id TEXT PRIMARY KEY,
                lock_key TEXT UNIQUE NOT NULL,
                tenant_id TEXT NOT NULL,
                acquired_at TIMESTAMP NOT NULL,
                expires_at TIMESTAMP NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """
            )
        )
        conn.commit()

    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


def test_sync_lock_acquire_release(db_session):
    """Test basic lock acquire and release."""
    tenant_id = "test-tenant-123"

    lock = SyncLock(db_session, tenant_id)

    # Should acquire lock successfully
    assert lock.acquire() is True
    assert lock._acquired is True

    # Release lock
    lock.release()
    assert lock._acquired is False


def test_sync_lock_prevents_concurrent_access(db_session):
    """Test that lock prevents concurrent access."""
    tenant_id = "test-tenant-456"

    # First lock
    lock1 = SyncLock(db_session, tenant_id)
    assert lock1.acquire() is True

    # Second lock for same tenant should fail
    lock2 = SyncLock(db_session, tenant_id)
    assert lock2.acquire() is False

    # After releasing first lock, second should succeed
    lock1.release()

    # Need a new lock instance after previous failure
    lock3 = SyncLock(db_session, tenant_id)
    assert lock3.acquire() is True
    lock3.release()


def test_sync_lock_different_tenants(db_session):
    """Test that different tenants can lock simultaneously."""
    tenant1 = "tenant-1"
    tenant2 = "tenant-2"

    lock1 = SyncLock(db_session, tenant1)
    lock2 = SyncLock(db_session, tenant2)

    # Both should acquire successfully
    assert lock1.acquire() is True
    assert lock2.acquire() is True

    lock1.release()
    lock2.release()


def test_sync_lock_context_manager_success(db_session):
    """Test lock as context manager - success case."""
    tenant_id = "test-tenant-ctx-1"

    # Should work without exceptions
    with SyncLock(db_session, tenant_id):
        # Lock is acquired
        pass

    # Lock should be released after context


def test_sync_lock_context_manager_conflict(db_session):
    """Test lock as context manager - conflict case."""
    tenant_id = "test-tenant-ctx-2"

    lock1 = SyncLock(db_session, tenant_id)
    lock1.acquire()

    # Second attempt should raise SyncLockError
    with pytest.raises(SyncLockError) as exc_info:
        with SyncLock(db_session, tenant_id):
            pass

    assert "already in progress" in str(exc_info.value)

    lock1.release()


def test_sync_lock_cleanup_stale_locks(db_session):
    """Test that expired locks are cleaned up."""
    tenant_id = "test-tenant-stale"

    # Insert an expired lock directly
    expired_time = datetime.utcnow() - timedelta(hours=1)
    db_session.execute(
        text(
            """
            INSERT INTO sync_locks (id, lock_key, tenant_id, acquired_at, expires_at)
            VALUES (:id, :lock_key, :tenant_id, :acquired_at, :expires_at)
        """
        ),
        {
            "id": "stale-lock-1",
            "lock_key": f"sync_{tenant_id}",
            "tenant_id": tenant_id,
            "acquired_at": expired_time,
            "expires_at": expired_time,
        },
    )
    db_session.commit()

    # New lock should clean up stale lock and acquire successfully
    lock = SyncLock(db_session, tenant_id)
    assert lock.acquire() is True

    lock.release()


def test_sync_lock_custom_timeout(db_session):
    """Test lock with custom timeout."""
    tenant_id = "test-tenant-timeout"

    # Create lock with short timeout
    lock = SyncLock(db_session, tenant_id, lock_timeout_minutes=1)

    assert lock.acquire() is True
    assert lock.lock_timeout_minutes == 1

    lock.release()
