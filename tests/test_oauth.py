"""Tests for OAuth functionality."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.models import Base, OAuthState, Tenant
from app.integrations.qbo.oauth import OAuthError, build_authorization_url, generate_state, validate_state


@pytest.fixture
def db_session():
    """Create a test database session."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


def test_generate_state(db_session):
    """Test state generation."""
    state = generate_state(db_session)

    assert state is not None
    assert len(state) > 0

    # Check that state was stored in database
    oauth_state = db_session.query(OAuthState).filter(OAuthState.state == state).first()
    assert oauth_state is not None
    assert oauth_state.expires_at > datetime.utcnow()
    assert oauth_state.used_at is None


def test_generate_state_with_tenant(db_session):
    """Test state generation with tenant ID."""
    tenant = Tenant(id="test-tenant-123", name="Test Tenant")
    db_session.add(tenant)
    db_session.commit()

    state = generate_state(db_session, tenant_id=tenant.id)

    oauth_state = db_session.query(OAuthState).filter(OAuthState.state == state).first()
    assert oauth_state.tenant_id == tenant.id


def test_generate_state_custom_expiry(db_session):
    """Test state generation with custom expiry."""
    state = generate_state(db_session, expires_minutes=5)

    oauth_state = db_session.query(OAuthState).filter(OAuthState.state == state).first()
    expected_expiry = datetime.utcnow() + timedelta(minutes=5)

    # Allow 1 second tolerance
    assert abs((oauth_state.expires_at - expected_expiry).total_seconds()) < 1


def test_validate_state_success(db_session):
    """Test successful state validation."""
    state = generate_state(db_session)

    # Validation should succeed
    result = validate_state(db_session, state)
    assert result is True

    # Check that state was marked as used
    oauth_state = db_session.query(OAuthState).filter(OAuthState.state == state).first()
    assert oauth_state.used_at is not None


def test_validate_state_invalid(db_session):
    """Test validation with invalid state."""
    with pytest.raises(OAuthError, match="Invalid state"):
        validate_state(db_session, "nonexistent-state")


def test_validate_state_already_used(db_session):
    """Test validation with already used state."""
    state = generate_state(db_session)

    # Use it once
    validate_state(db_session, state)

    # Try to use again
    with pytest.raises(OAuthError, match="already used"):
        validate_state(db_session, state)


def test_validate_state_expired(db_session):
    """Test validation with expired state."""
    # Create an expired state directly
    expired_state = OAuthState(
        id="test-id",
        state="expired-state",
        expires_at=datetime.utcnow() - timedelta(minutes=1),  # 1 minute ago
    )
    db_session.add(expired_state)
    db_session.commit()

    with pytest.raises(OAuthError, match="expired"):
        validate_state(db_session, "expired-state")


def test_build_authorization_url():
    """Test authorization URL construction."""
    # Save original values
    original_client_id = settings.INTUIT_CLIENT_ID
    original_redirect_url = settings.INTUIT_REDIRECT_URL
    original_scopes = settings.INTUIT_SCOPES

    try:
        settings.INTUIT_CLIENT_ID = "test-client-id"
        settings.INTUIT_REDIRECT_URL = "http://localhost:8000/callback"
        settings.INTUIT_SCOPES = "com.intuit.quickbooks.accounting"

        state = "test-state-123"
        url = build_authorization_url(state)

        # Check that URL contains expected components
        assert settings.intuit_auth_url in url
        assert "client_id=test-client-id" in url
        assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fcallback" in url
        assert "response_type=code" in url
        assert "scope=com.intuit.quickbooks.accounting" in url
        assert "state=test-state-123" in url

    finally:
        settings.INTUIT_CLIENT_ID = original_client_id
        settings.INTUIT_REDIRECT_URL = original_redirect_url
        settings.INTUIT_SCOPES = original_scopes


def test_build_authorization_url_params_encoded():
    """Test that authorization URL parameters are properly encoded."""
    original_client_id = settings.INTUIT_CLIENT_ID
    original_redirect_url = settings.INTUIT_REDIRECT_URL

    try:
        settings.INTUIT_CLIENT_ID = "client with spaces"
        settings.INTUIT_REDIRECT_URL = "http://example.com/callback?param=value"

        state = "state with spaces"
        url = build_authorization_url(state)

        # Check URL encoding
        assert "client+with+spaces" in url or "client%20with%20spaces" in url
        assert "state+with+spaces" in url or "state%20with%20spaces" in url
        assert "?" in url
        assert "=" in url

    finally:
        settings.INTUIT_CLIENT_ID = original_client_id
        settings.INTUIT_REDIRECT_URL = original_redirect_url
