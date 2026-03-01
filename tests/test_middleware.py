"""Tests for middleware (API key protection, request ID)."""
from fastapi.testclient import TestClient

from app.main import app


def test_request_id_added_to_response():
    """Test that request ID is added to response headers."""
    with TestClient(app) as client:
        response = client.get("/health")
        assert "X-Request-ID" in response.headers
        request_id = response.headers["X-Request-ID"]
        assert len(request_id) > 0


def test_request_id_accepted_from_client():
    """Test that client-provided request ID is preserved."""
    with TestClient(app) as client:
        custom_id = "test-request-123"
        response = client.get("/health", headers={"X-Request-ID": custom_id})
        assert response.headers["X-Request-ID"] == custom_id


def test_api_endpoints_open_without_api_key(monkeypatch):
    """Test that API endpoints are open when API_KEY is not set."""
    # Ensure API_KEY is not set
    monkeypatch.setenv("API_KEY", "")

    # Reload settings
    from app.core import config

    config.settings = config.Settings()

    # Reload app to pick up new settings
    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # Should allow access without API key
        response = client.get("/api/qbo/connection")
        # May return 200 or error, but shouldn't be 401 from API key
        assert response.status_code != 401 or "API key" not in response.json().get("detail", "")


def test_api_key_protection_enabled(monkeypatch):
    """Test that API key protection works when enabled."""
    # Set API_KEY
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    # Reload settings
    from app.core import config

    config.settings = config.Settings()

    # Reload app
    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # Without API key - should be 401
        response = client.get("/api/qbo/connection")
        assert response.status_code == 401
        assert "API key" in response.json()["detail"]

        # With wrong API key - should be 401
        response = client.get("/api/qbo/connection", headers={"X-API-Key": "wrong-key"})
        assert response.status_code == 401
        assert "Invalid API key" in response.json()["detail"]

        # With correct API key - should pass (may have other errors, but not 401)
        response = client.get("/api/qbo/connection", headers={"X-API-Key": "test-secret-key-123"})
        # Should not be API key error
        if response.status_code == 401:
            assert "API key" not in response.json().get("detail", "")


def test_health_endpoints_always_accessible(monkeypatch):
    """Test that /health and /ready are accessible even with API key enabled."""
    # Set API_KEY
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    # Reload settings
    from app.core import config

    config.settings = config.Settings()

    # Reload app
    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # Health endpoint should work without API key
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

        # Ready endpoint should work without API key
        response = client.get("/ready")
        # Should not be 401 (may be 503 if DB not ready)
        assert response.status_code in [200, 503]


def test_metrics_endpoint_accessible(monkeypatch):
    """Test that /metrics endpoint is accessible without API key."""
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    from app.core import config

    config.settings = config.Settings()

    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # Metrics should work without API key
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "sync" in response.json()
        assert "qbo_api" in response.json()
        assert "pdf" in response.json()


def test_oauth_start_accessible_without_api_key(monkeypatch):
    """Test that OAuth start endpoint is accessible without API key.

    This is required because browser redirects cannot include custom headers.
    """
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    from app.core import config

    config.settings = config.Settings()

    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # OAuth start should work without API key (browser redirect scenario)
        response = client.get("/api/auth/qbo/start", follow_redirects=False)
        # Should NOT return 401 unauthorized (API key error)
        # May return 500 if DB not set up, but that's different from auth error
        assert response.status_code != 401
        # Verify it's not an API key error
        if response.status_code >= 400:
            detail = response.json().get("detail", "")
            assert "API key" not in detail


def test_oauth_callback_accessible_without_api_key(monkeypatch):
    """Test that OAuth callback endpoint is accessible without API key.

    The callback might return errors for missing query params, but should not
    fail due to API key validation.
    """
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    from app.core import config

    config.settings = config.Settings()

    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # OAuth callback without API key should NOT return 401
        # (may return 400 for missing code/state, which is acceptable)
        response = client.get("/api/auth/qbo/callback")
        assert response.status_code != 401
        # If it's an error, it should not be about API key
        if response.status_code >= 400:
            detail = response.json().get("detail", "")
            assert "API key" not in detail


def test_protected_endpoints_require_api_key(monkeypatch):
    """Test that business endpoints still require API key when enabled."""
    monkeypatch.setenv("API_KEY", "test-secret-key-123")

    from app.core import config

    config.settings = config.Settings()

    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # /api/qbo/connection without API key - should be 401
        response = client.get("/api/qbo/connection")
        assert response.status_code == 401
        assert "API key" in response.json()["detail"]

        # /api/qbo/connection with correct API key - should pass
        response = client.get("/api/qbo/connection", headers={"X-API-Key": "test-secret-key-123"})
        # Should not be API key error (may have other errors)
        if response.status_code == 401:
            assert "API key" not in response.json().get("detail", "")


def test_oauth_and_protected_endpoints_with_api_key_unset(monkeypatch):
    """Test that all endpoints are accessible when API_KEY is not set."""
    monkeypatch.setenv("API_KEY", "")

    from app.core import config

    config.settings = config.Settings()

    from importlib import reload

    from app import main

    reload(main)

    with TestClient(main.app) as client:
        # OAuth start should work
        response = client.get("/api/auth/qbo/start", follow_redirects=False)
        assert response.status_code != 401

        # OAuth callback should work
        response = client.get("/api/auth/qbo/callback")
        assert response.status_code != 401

        # Protected endpoint should also work (no API key enforcement)
        response = client.get("/api/qbo/connection")
        # Should not be 401 with API key message
        if response.status_code == 401:
            detail = response.json().get("detail", "")
            assert "API key" not in detail
