"""Integration tests for /api/playbook endpoints."""
from datetime import datetime
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core import middleware as middleware_module
from app.db.models import Base, Tenant, generate_uuid
from app.main import app


@pytest.fixture(scope="function")
def db_session():
    """Create in-memory SQLite database for testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    yield session

    session.close()


@pytest.fixture(scope="function")
def test_client(db_session):
    """Create test client with mocked database."""

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    from app.db.session import get_db

    app.dependency_overrides[get_db] = override_get_db

    client = TestClient(app)
    yield client

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def seed_tenant(db_session):
    """Seed test database with tenant."""
    tenant = Tenant(id=generate_uuid(), name="Test Tenant", created_at=datetime.utcnow())
    db_session.add(tenant)
    db_session.commit()
    return tenant


def test_get_playbook_returns_defaults(test_client, seed_tenant):
    """Test GET /api/playbook returns default playbook."""
    # Without API key requirement
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        response = test_client.get("/api/playbook")

        assert response.status_code == 200
        data = response.json()

        assert "system_prompt" in data
        assert "router_prompt" in data
        assert "composer_prompt" in data
        assert "tone_prefs_json" in data
        assert "updated_at" in data

        # Check that prompts are not empty
        assert len(data["system_prompt"]) > 0
        assert len(data["router_prompt"]) > 100
        assert len(data["composer_prompt"]) > 100


def test_get_playbook_requires_api_key_when_configured(test_client, seed_tenant):
    """Test GET /api/playbook requires API key when configured."""
    with patch.object(settings, "API_KEY", "test-secret-key"), patch.object(
        middleware_module.config.settings, "API_KEY", "test-secret-key"
    ):
        # Without API key
        response = test_client.get("/api/playbook")
        assert response.status_code == 401

        # With valid API key
        response = test_client.get("/api/playbook", headers={"X-API-Key": "test-secret-key"})
        assert response.status_code == 200


def test_put_playbook_updates_prompts(test_client, seed_tenant):
    """Test PUT /api/playbook updates playbook."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        # First, get the current playbook
        response = test_client.get("/api/playbook")
        assert response.status_code == 200
        original = response.json()

        # Update system prompt
        update_data = {"system_prompt": "Updated system prompt for testing."}

        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 200
        data = response.json()

        # Check that system_prompt was updated
        assert data["system_prompt"] == "Updated system prompt for testing."

        # Check that other prompts remain unchanged
        assert data["router_prompt"] == original["router_prompt"]
        assert data["composer_prompt"] == original["composer_prompt"]


def test_put_playbook_partial_update(test_client, seed_tenant):
    """Test PUT /api/playbook accepts partial updates."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        # Update only router_prompt
        update_data = {"router_prompt": "New router prompt for testing purposes."}

        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 200
        data = response.json()

        assert data["router_prompt"] == "New router prompt for testing purposes."
        # Other fields should remain at defaults
        assert len(data["system_prompt"]) > 0
        assert len(data["composer_prompt"]) > 100


def test_put_playbook_validates_length(test_client, seed_tenant):
    """Test PUT /api/playbook validates prompt length."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        # Too short (< 10 chars)
        update_data = {"system_prompt": "short"}

        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 422  # Validation error


def test_put_playbook_requires_api_key_when_configured(test_client, seed_tenant):
    """Test PUT /api/playbook requires API key when configured."""
    with patch.object(settings, "API_KEY", "test-secret-key"), patch.object(
        middleware_module.config.settings, "API_KEY", "test-secret-key"
    ):
        update_data = {"system_prompt": "Updated system prompt for testing."}

        # Without API key
        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 401

        # With valid API key
        response = test_client.put("/api/playbook", json=update_data, headers={"X-API-Key": "test-secret-key"})
        assert response.status_code == 200


def test_put_playbook_updates_tone_prefs(test_client, seed_tenant):
    """Test PUT /api/playbook can update tone preferences."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        import json

        tone_prefs = json.dumps({"friendly_max_days": 5, "firm_max_days": 20, "final_min_days": 21})

        update_data = {"tone_prefs_json": tone_prefs}

        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 200
        data = response.json()

        assert data["tone_prefs_json"] == tone_prefs


def test_get_and_put_playbook_persistence(test_client, seed_tenant):
    """Test that playbook updates persist across requests."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        # Update playbook
        update_data = {"system_prompt": "Persistent test prompt."}
        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 200

        # Get playbook again
        response = test_client.get("/api/playbook")
        assert response.status_code == 200
        data = response.json()

        # Should have persisted
        assert data["system_prompt"] == "Persistent test prompt."


def test_post_playbook_reset_deletes_and_returns_defaults(test_client, seed_tenant):
    """Test POST /api/playbook/reset deletes row and returns defaults."""
    with patch.object(settings, "API_KEY", ""), patch.object(middleware_module.config.settings, "API_KEY", ""):
        # First, update playbook
        update_data = {"system_prompt": "Custom system prompt."}
        response = test_client.put("/api/playbook", json=update_data)
        assert response.status_code == 200

        # Verify it was updated
        response = test_client.get("/api/playbook")
        assert response.status_code == 200
        assert response.json()["system_prompt"] == "Custom system prompt."

        # Reset playbook
        response = test_client.post("/api/playbook/reset")
        assert response.status_code == 200
        data = response.json()

        # Should return defaults
        assert data["system_prompt"] == "You are a helpful AR collections copilot assistant."
        assert len(data["router_prompt"]) > 100
        assert len(data["composer_prompt"]) > 100

        # Verify reset persisted
        response = test_client.get("/api/playbook")
        assert response.status_code == 200
        # Should create new playbook with defaults
        assert response.json()["system_prompt"] == "You are a helpful AR collections copilot assistant."


def test_post_playbook_reset_requires_api_key_when_configured(test_client, seed_tenant):
    """Test POST /api/playbook/reset requires API key when configured."""
    with patch.object(settings, "API_KEY", "test-secret-key"), patch.object(
        middleware_module.config.settings, "API_KEY", "test-secret-key"
    ):
        # Without API key
        response = test_client.post("/api/playbook/reset")
        assert response.status_code == 401

        # With valid API key
        response = test_client.post("/api/playbook/reset", headers={"X-API-Key": "test-secret-key"})
        assert response.status_code == 200
