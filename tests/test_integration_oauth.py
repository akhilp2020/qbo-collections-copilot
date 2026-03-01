"""Integration tests for OAuth flow with mocked Intuit endpoints."""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, OAuthState, QBOConnection, Tenant
from app.db.session import get_db
from app.main import app
from app.security.crypto import decrypt


@pytest.fixture
def db_session():
    """Create a test database session."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def client(db_session):
    """Create a test client with database override."""

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def set_test_config():
    """Set test configuration values."""
    original_values = {
        "INTUIT_CLIENT_ID": settings.INTUIT_CLIENT_ID,
        "INTUIT_CLIENT_SECRET": settings.INTUIT_CLIENT_SECRET,
        "INTUIT_REDIRECT_URL": settings.INTUIT_REDIRECT_URL,
        "APP_ENCRYPTION_KEY": settings.APP_ENCRYPTION_KEY,
        "API_KEY": settings.API_KEY,
    }

    settings.INTUIT_CLIENT_ID = "test-client-id"
    settings.INTUIT_CLIENT_SECRET = "test-client-secret"
    settings.INTUIT_REDIRECT_URL = "http://localhost:8000/api/auth/qbo/callback"
    settings.APP_ENCRYPTION_KEY = "test-encryption-key-32-chars-min-123456"
    settings.API_KEY = ""  # Disable API key protection for integration tests

    yield

    # Restore original values
    for key, value in original_values.items():
        setattr(settings, key, value)


def test_oauth_start_flow(client, db_session, set_test_config):
    """Test starting OAuth flow creates state and redirects."""
    response = client.get("/api/auth/qbo/start", follow_redirects=False)

    assert response.status_code == 307  # Redirect
    assert "Location" in response.headers

    redirect_url = response.headers["Location"]
    assert settings.intuit_auth_url in redirect_url
    assert "client_id=test-client-id" in redirect_url
    assert "response_type=code" in redirect_url
    assert "state=" in redirect_url

    # Verify state was created in database
    states = db_session.query(OAuthState).all()
    assert len(states) == 1
    assert states[0].used_at is None


def test_oauth_start_flow_creates_tenant(client, db_session, set_test_config):
    """Test that starting OAuth flow creates default tenant."""
    response = client.get("/api/auth/qbo/start", follow_redirects=False)

    assert response.status_code == 307

    # Check tenant was created
    tenants = db_session.query(Tenant).all()
    assert len(tenants) == 1
    assert tenants[0].name == settings.TENANT_NAME


@pytest.mark.respx(base_url=settings.intuit_token_url)
@pytest.mark.asyncio
async def test_oauth_callback_success(client, db_session, set_test_config, respx_mock):
    """Test successful OAuth callback with mocked token exchange."""
    # Create state
    from app.integrations.qbo.oauth import generate_state

    state = generate_state(db_session)

    # Mock Intuit token endpoint
    mock_token_response = {
        "access_token": "test-access-token-12345",
        "refresh_token": "test-refresh-token-67890",
        "expires_in": 3600,
        "x_refresh_token_expires_in": 8726400,
        "token_type": "bearer",
    }

    respx_mock.post(settings.intuit_token_url).mock(return_value=httpx.Response(200, json=mock_token_response))

    # Make callback request
    response = client.get(f"/api/auth/qbo/callback?code=test-code&state={state}&realmId=test-realm-123")

    assert response.status_code == 200
    data = response.json()

    assert data["status"] == "connected"
    assert data["realm_id"] == "test-realm-123"
    assert "expires_at" in data

    # Verify token exchange request was made correctly
    assert len(respx_mock.calls) == 1
    request = respx_mock.calls[0].request

    # Check Authorization header (Basic auth)
    assert "Authorization" in request.headers
    assert request.headers["Authorization"].startswith("Basic ")

    # Check request body
    assert b"grant_type=authorization_code" in request.content
    assert b"code=test-code" in request.content

    # Verify tokens were stored encrypted in database
    connection = db_session.query(QBOConnection).first()
    assert connection is not None
    assert connection.realm_id == "test-realm-123"
    assert connection.encrypted_access_token is not None
    assert connection.encrypted_refresh_token is not None

    # Verify tokens can be decrypted
    decrypted_access = decrypt(connection.encrypted_access_token)
    decrypted_refresh = decrypt(connection.encrypted_refresh_token)
    assert decrypted_access == "test-access-token-12345"
    assert decrypted_refresh == "test-refresh-token-67890"

    # Verify state was marked as used
    oauth_state = db_session.query(OAuthState).filter(OAuthState.state == state).first()
    assert oauth_state.used_at is not None


@pytest.mark.respx(base_url=settings.intuit_token_url)
def test_oauth_callback_invalid_state(client, db_session, set_test_config):
    """Test OAuth callback with invalid state."""
    response = client.get("/api/auth/qbo/callback?code=test-code&state=invalid-state&realmId=test-realm")

    assert response.status_code == 400
    assert "Invalid state" in response.json()["detail"]


@pytest.mark.respx(base_url=settings.intuit_token_url)
def test_oauth_callback_expired_state(client, db_session, set_test_config):
    """Test OAuth callback with expired state."""
    from datetime import datetime, timedelta

    from app.db.models import generate_uuid

    # Create expired state
    expired_state = OAuthState(
        id=generate_uuid(), state="expired-state", expires_at=datetime.utcnow() - timedelta(minutes=1)
    )
    db_session.add(expired_state)
    db_session.commit()

    response = client.get("/api/auth/qbo/callback?code=test-code&state=expired-state&realmId=test-realm")

    assert response.status_code == 400
    assert "expired" in response.json()["detail"].lower()


@pytest.mark.respx(base_url=settings.intuit_token_url)
@pytest.mark.asyncio
async def test_oauth_callback_token_exchange_failure(client, db_session, set_test_config, respx_mock):
    """Test OAuth callback when token exchange fails."""
    from app.integrations.qbo.oauth import generate_state

    state = generate_state(db_session)

    # Mock failed token endpoint
    respx_mock.post(settings.intuit_token_url).mock(return_value=httpx.Response(400, json={"error": "invalid_grant"}))

    response = client.get(f"/api/auth/qbo/callback?code=bad-code&state={state}&realmId=test-realm")

    assert response.status_code == 400
    assert "Token exchange failed" in response.json()["detail"]


def test_get_connection_status_not_connected(client, db_session, set_test_config):
    """Test getting connection status when not connected."""
    response = client.get("/api/qbo/connection")

    assert response.status_code == 200
    data = response.json()
    assert data["connected"] is False
    assert data["realm_id"] is None


def test_get_connection_status_connected(client, db_session, set_test_config):
    """Test getting connection status when connected."""
    from datetime import datetime, timedelta

    from app.db.models import generate_uuid
    from app.security.crypto import encrypt

    # Create tenant and connection
    tenant = Tenant(id=generate_uuid(), name="Test Tenant")
    db_session.add(tenant)
    db_session.commit()

    connection = QBOConnection(
        id=generate_uuid(),
        tenant_id=tenant.id,
        realm_id="test-realm-123",
        encrypted_access_token=encrypt("test-access-token"),
        encrypted_refresh_token=encrypt("test-refresh-token"),
        token_expiry=datetime.utcnow() + timedelta(hours=1),
    )
    db_session.add(connection)
    db_session.commit()

    response = client.get("/api/qbo/connection")

    assert response.status_code == 200
    data = response.json()
    assert data["connected"] is True
    assert data["realm_id"] == "test-realm-123"
    assert "expires_at" in data
    assert "last_connected_at" in data


def test_disconnect_qbo(client, db_session, set_test_config):
    """Test disconnecting QBO connection."""
    from datetime import datetime

    from app.db.models import generate_uuid
    from app.security.crypto import encrypt

    # Create tenant and connection
    tenant = Tenant(id=generate_uuid(), name="Test Tenant")
    db_session.add(tenant)
    db_session.commit()

    connection = QBOConnection(
        id=generate_uuid(),
        tenant_id=tenant.id,
        realm_id="test-realm-123",
        encrypted_access_token=encrypt("test-access-token"),
        encrypted_refresh_token=encrypt("test-refresh-token"),
        token_expiry=datetime.utcnow(),
    )
    db_session.add(connection)
    db_session.commit()

    # Disconnect
    response = client.post("/api/qbo/disconnect")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "disconnected"

    # Verify connection was cleared
    db_session.refresh(connection)
    assert connection.realm_id is None
    assert connection.encrypted_access_token is None
    assert connection.encrypted_refresh_token is None


def test_disconnect_when_not_connected(client, db_session, set_test_config):
    """Test disconnecting when there's no active connection."""
    response = client.post("/api/qbo/disconnect")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "not_connected"


def test_oauth_callback_missing_params(client, db_session, set_test_config):
    """Test OAuth callback with missing parameters returns helpful error."""
    # No parameters at all
    response = client.get("/api/auth/qbo/callback")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "missing_oauth_params"
    assert "/api/auth/qbo/start" in data["message"]


def test_oauth_callback_missing_code(client, db_session, set_test_config):
    """Test OAuth callback with missing code parameter."""
    response = client.get("/api/auth/qbo/callback?state=test-state&realmId=test-realm")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "missing_oauth_params"


def test_oauth_callback_missing_state(client, db_session, set_test_config):
    """Test OAuth callback with missing state parameter."""
    response = client.get("/api/auth/qbo/callback?code=test-code&realmId=test-realm")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "missing_oauth_params"


def test_oauth_callback_missing_realm_id(client, db_session, set_test_config):
    """Test OAuth callback with missing realmId parameter."""
    response = client.get("/api/auth/qbo/callback?code=test-code&state=test-state")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "missing_oauth_params"


def test_oauth_callback_intuit_error(client, db_session, set_test_config):
    """Test OAuth callback when Intuit returns an error."""
    response = client.get("/api/auth/qbo/callback?error=access_denied&error_description=User+denied+access")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "intuit_oauth_error"
    assert data["error_code"] == "access_denied"
    assert "denied" in data["error_description"].lower()


def test_oauth_callback_intuit_error_no_description(client, db_session, set_test_config):
    """Test OAuth callback when Intuit returns an error without description."""
    response = client.get("/api/auth/qbo/callback?error=server_error")

    assert response.status_code == 400
    data = response.json()["detail"]
    assert data["error"] == "intuit_oauth_error"
    assert data["error_code"] == "server_error"
    assert "failed" in data["error_description"].lower()


def test_oauth_start_returns_redirect(client, db_session, set_test_config):
    """Test that OAuth start endpoint returns a redirect (not 422)."""
    response = client.get("/api/auth/qbo/start", follow_redirects=False)

    # Should be a redirect, not 422 Unprocessable Entity
    assert response.status_code in [302, 307]
    assert "Location" in response.headers
