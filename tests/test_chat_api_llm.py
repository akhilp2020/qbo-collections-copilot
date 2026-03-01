"""Integration tests for /api/chat with mocked LLM."""

import json
import os
from datetime import date, datetime
from decimal import Decimal
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, CustomerCache, InvoiceCache, Tenant, generate_uuid
from app.main import app


# Test database setup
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
    previous_api_key = settings.API_KEY
    settings.API_KEY = ""

    yield session

    session.close()
    settings.API_KEY = previous_api_key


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
def seed_data(db_session):
    """Seed test database with tenant, invoices, and customers."""
    # Create tenant
    tenant = Tenant(id=generate_uuid(), name="Test Tenant", created_at=datetime.utcnow())
    db_session.add(tenant)

    # Create customers
    customer1 = CustomerCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_customer_id="67",
        display_name="Acme Corp",
        primary_email="billing@acme.com",
        raw_json=None,
        last_synced_at=datetime.utcnow(),
    )
    customer2 = CustomerCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_customer_id="68",
        display_name="TechStart Inc",
        primary_email="ar@techstart.com",
        raw_json=None,
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(customer1)
    db_session.add(customer2)

    # Create invoices
    today = date.today()
    invoice1 = InvoiceCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_invoice_id="145",
        doc_number="1032",
        qbo_customer_id="67",
        txn_date=date(2026, 1, 15),
        due_date=date(2026, 2, 12),
        total_amt=Decimal("2450.00"),
        balance=Decimal("2450.00"),
        currency="USD",
        status="open",
        raw_json=None,
        last_synced_at=datetime.utcnow(),
    )
    invoice2 = InvoiceCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_invoice_id="146",
        doc_number="1033",
        qbo_customer_id="68",
        txn_date=date(2026, 1, 20),
        due_date=date(2026, 2, 19),
        total_amt=Decimal("1200.00"),
        balance=Decimal("1200.00"),
        currency="USD",
        status="open",
        raw_json=None,
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(invoice1)
    db_session.add(invoice2)

    db_session.commit()

    return {"tenant": tenant, "invoice1": invoice1, "invoice2": invoice2}


def test_chat_with_llm_disabled_uses_deterministic(test_client, seed_data):
    """Test chat with LLM_PROVIDER=none uses deterministic routing."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "none"}):
        session_id = generate_uuid()

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "What AR should I chase today?",
            },
        )

        assert response.status_code == 200
        data = response.json()

        assert "assistant_message" in data
        assert "chat_items" in data
        assert "artifact" in data
        assert "context" in data
        assert data["meta"]["pipeline"] == "deterministic"
        assert data["meta"]["router"] == "deterministic"
        assert data["meta"]["composer"] == "deterministic"
        assert data["meta"]["llm_available"] is False
        assert data["meta"]["llm_requested"] is False


def test_chat_with_use_llm_true_but_unavailable_stays_deterministic(test_client, seed_data):
    """When LLM is unavailable, explicit use_llm=true still returns deterministic output."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "none"}, clear=False):
        session_id = generate_uuid()
        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "Help",
                "use_llm": True,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["pipeline"] == "deterministic"
        assert data["meta"]["llm_available"] is False
        assert data["meta"]["llm_requested"] is True


def test_chat_with_mocked_llm_router(test_client, seed_data):
    """Test chat with mocked LLM router output."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"}):
        with patch("app.llm.openai_provider.OpenAI") as mock_openai:
            # Mock OpenAI response for router
            mock_client = MagicMock()
            router_completion = MagicMock()
            router_completion.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "intent": "TOP_AR_TO_CHASE",
                                "params": {},
                                "artifact_request": "none",
                            }
                        )
                    )
                )
            ]

            composer_completion = MagicMock()
            composer_completion.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "assistant_message": "LLM OK",
                                "chat_items": [],
                                "artifact": {"type": "none"},
                                "suggested_prompts": [],
                            }
                        )
                    )
                )
            ]

            mock_client.chat.completions.create.side_effect = [router_completion, composer_completion]
            mock_openai.return_value = mock_client

            session_id = generate_uuid()

            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "What AR should I chase?",
                    "use_llm": True,
                },
            )

            assert response.status_code == 200
            data = response.json()

            # Should have processed successfully
            assert "assistant_message" in data
            assert data["meta"]["pipeline"] == "llm"
            assert data["meta"]["router"] == "llm"
            assert data["meta"]["llm_available"] is True
            assert data["meta"]["llm_requested"] is True


def test_chat_with_use_llm_false_forces_deterministic_even_when_available(test_client, seed_data):
    """Explicit use_llm=false should bypass LLM path."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"}):
        with patch("app.llm.openai_provider.OpenAI") as mock_openai:
            # If deterministic is forced, OpenAI client should not be needed.
            mock_openai.side_effect = AssertionError("OpenAI should not be initialized when use_llm=false")

            session_id = generate_uuid()
            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "Help",
                    "use_llm": False,
                },
            )

            assert response.status_code == 200
            data = response.json()
            assert data["meta"]["pipeline"] == "deterministic"
            assert data["meta"]["llm_available"] is True
            assert data["meta"]["llm_requested"] is False


def test_chat_with_mocked_llm_composer(test_client, seed_data):
    """Test chat with mocked LLM composer output."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"}):
        with patch("app.llm.openai_provider.OpenAI") as mock_openai:
            # Mock OpenAI client
            mock_client = MagicMock()

            # Router response
            router_response = MagicMock()
            router_response.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "intent": "OPEN_INVOICE",
                                "params": {"invoice_id": "145"},
                                "artifact_request": "invoice",
                            }
                        )
                    )
                )
            ]

            # Composer response
            composer_response = MagicMock()
            composer_response.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "assistant_message": "Here's Invoice 1032 for Acme Corp.",
                                "chat_items": [],
                                "artifact": {
                                    "type": "invoice",
                                    "title": "Invoice 1032",
                                    "payload": {
                                        "qbo_invoice_id": "145",
                                        "doc_number": "1032",
                                        "customer_name": "Acme Corp",
                                        "balance": 2450.0,
                                    },
                                },
                                "suggested_prompts": ["Draft email", "Show PDF"],
                            }
                        )
                    )
                )
            ]

            # Return router response first, then composer response
            mock_client.chat.completions.create.side_effect = [router_response, composer_response]
            mock_openai.return_value = mock_client

            session_id = generate_uuid()

            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "Open invoice 1032",
                },
            )

            assert response.status_code == 200
            data = response.json()

            assert "Invoice 1032" in data["assistant_message"]
            assert data["artifact"]["type"] == "invoice"
            assert data["meta"]["pipeline"] == "llm"
            assert data["meta"]["router"] == "llm"
            assert data["meta"]["composer"] == "llm"


def test_chat_llm_falls_back_on_invalid_router_output(test_client, seed_data):
    """Test that invalid LLM router output falls back to deterministic."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"}):
        with patch("app.llm.openai_provider.OpenAI") as mock_openai:
            # Mock OpenAI with invalid router output
            mock_client = MagicMock()
            mock_completion = MagicMock()
            mock_completion.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "intent": "INVALID_INTENT",  # Invalid
                                "params": {},
                            }
                        )
                    )
                )
            ]
            mock_client.chat.completions.create.return_value = mock_completion
            mock_openai.return_value = mock_client

            session_id = generate_uuid()

            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "What AR should I chase?",
                },
            )

            # Should still work via deterministic fallback
            assert response.status_code == 200
            data = response.json()
            assert data["meta"]["router"] == "deterministic"


def test_chat_llm_grounding_validation(test_client, seed_data):
    """Test that LLM output is validated against FactPack."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "test-key"}):
        with patch("app.llm.openai_provider.OpenAI") as mock_openai:
            mock_client = MagicMock()

            # Router response
            router_response = MagicMock()
            router_response.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "intent": "OPEN_INVOICE",
                                "params": {"invoice_id": "145"},
                                "artifact_request": "invoice",
                            }
                        )
                    )
                )
            ]

            # Composer response with INVALID invoice ID
            composer_response = MagicMock()
            composer_response.choices = [
                MagicMock(
                    message=MagicMock(
                        content=json.dumps(
                            {
                                "assistant_message": "Here's Invoice 9999",  # Invalid
                                "chat_items": [],
                                "artifact": {
                                    "type": "invoice",
                                    "title": "Invoice 9999",
                                    "payload": {
                                        "qbo_invoice_id": "9999",  # Not in FactPack
                                    },
                                },
                                "suggested_prompts": [],
                            }
                        )
                    )
                )
            ]

            mock_client.chat.completions.create.side_effect = [router_response, composer_response]
            mock_openai.return_value = mock_client

            session_id = generate_uuid()

            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "Open invoice 145",
                },
            )

            assert response.status_code == 200
            data = response.json()

            # Validation should have cleared the invalid artifact
            assert data["artifact"]["type"] == "none"
            assert "error" in data["assistant_message"].lower()


def test_chat_llm_composer_exception_falls_back_deterministically(test_client, seed_data):
    """LLM composer errors should return deterministic response with fallback metadata."""
    with patch.dict(os.environ, {"LLM_PROVIDER": "openai", "OPENAI_API_KEY": "fake-key"}):
        with patch("app.copilot.service_llm.get_llm_provider") as mock_get_provider:
            provider = MagicMock()
            provider.generate_router_output.return_value = {
                "intent": "TOP_AR_TO_CHASE",
                "params": {},
                "artifact_request": "none",
            }
            provider.generate_composer_output.side_effect = RuntimeError("simulated llm failure")
            mock_get_provider.return_value = provider

            session_id = generate_uuid()
            response = test_client.post(
                "/api/chat",
                json={
                    "session_id": session_id,
                    "message": "What AR should I chase today?",
                },
            )

            assert response.status_code == 200
            data = response.json()
            assert data["meta"]["pipeline"] == "deterministic"
            assert data["meta"]["composer"] == "deterministic"
            assert data["meta"]["fallback_reason"] == "composer_fallback"
            assert "assistant_message" in data
