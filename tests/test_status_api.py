"""Tests for /api/status LLM diagnostics and API key protection."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core import config
from app.core.config import settings
from app.db.models import Base
from app.main import app


def _make_test_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SessionLocal = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    def override_get_db():
        try:
            yield db
        finally:
            pass

    from app.db.session import get_db

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return client, db


def test_status_requires_api_key_when_configured():
    previous_api_key = config.settings.API_KEY
    config.settings.API_KEY = "testkey123"
    settings.API_KEY = "testkey123"
    client, db = _make_test_client()
    try:
        unauthorized = client.get("/api/status")
        assert unauthorized.status_code == 401

        authorized = client.get("/api/status", headers={"X-API-Key": "testkey123"})
        assert authorized.status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        config.settings.API_KEY = previous_api_key
        settings.API_KEY = previous_api_key


def test_status_reports_llm_disabled_and_enabled(monkeypatch):
    previous_api_key = config.settings.API_KEY
    config.settings.API_KEY = "testkey123"
    settings.API_KEY = "testkey123"
    client, db = _make_test_client()
    try:
        monkeypatch.setenv("LLM_PROVIDER", "openai")
        monkeypatch.setenv("OPENAI_API_KEY", "")
        response_disabled = client.get("/api/status", headers={"X-API-Key": "testkey123"})
        assert response_disabled.status_code == 200
        payload_disabled = response_disabled.json()
        assert payload_disabled["llm_provider"] == "openai"
        assert payload_disabled["llm_enabled"] is False
        assert payload_disabled["reason"] == "missing_api_key"
        assert payload_disabled["allow_ui_toggle"] is True

        monkeypatch.setenv("OPENAI_API_KEY", "fake-key")
        monkeypatch.setenv("OPENAI_MODEL", "fake-model")
        response_enabled = client.get("/api/status", headers={"X-API-Key": "testkey123"})
        assert response_enabled.status_code == 200
        payload_enabled = response_enabled.json()
        assert payload_enabled["llm_provider"] == "openai"
        assert payload_enabled["llm_enabled"] is True
        assert payload_enabled["openai_model"] == "fake-model"
        assert payload_enabled["reason"] == "enabled"
        assert payload_enabled["allow_ui_toggle"] is True
    finally:
        app.dependency_overrides.clear()
        db.close()
        config.settings.API_KEY = previous_api_key
        settings.API_KEY = previous_api_key
