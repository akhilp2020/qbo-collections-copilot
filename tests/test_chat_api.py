"""Integration tests for /api/chat endpoint."""
import json
import os
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.crud import upsert_customer, upsert_invoice
from app.db.models import Base, Tenant
from app.main import app


@pytest.fixture(scope="function")
def test_db():
    """Create in-memory SQLite database for testing."""
    # Create in-memory database
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Create all tables
    Base.metadata.create_all(bind=engine)

    previous_api_key = settings.API_KEY
    settings.API_KEY = ""  # Keep chat tests in open mode unless test overrides it explicitly.
    previous_llm_provider = os.environ.get("LLM_PROVIDER")
    previous_openai_api_key = os.environ.get("OPENAI_API_KEY")
    os.environ["LLM_PROVIDER"] = "none"
    os.environ["OPENAI_API_KEY"] = ""

    # Create test session
    db = TestingSessionLocal()

    # Create default tenant
    tenant = Tenant(id=str(uuid.uuid4()), name="Test Tenant")
    db.add(tenant)
    db.commit()

    yield db, tenant.id

    db.close()
    settings.API_KEY = previous_api_key
    if previous_llm_provider is None:
        os.environ.pop("LLM_PROVIDER", None)
    else:
        os.environ["LLM_PROVIDER"] = previous_llm_provider
    if previous_openai_api_key is None:
        os.environ.pop("OPENAI_API_KEY", None)
    else:
        os.environ["OPENAI_API_KEY"] = previous_openai_api_key


@pytest.fixture(scope="function")
def client(test_db):
    """Create test client with dependency override."""
    db, tenant_id = test_db

    # Override get_db dependency
    def override_get_db():
        try:
            yield db
        finally:
            pass

    from app.db.session import get_db

    app.dependency_overrides[get_db] = override_get_db

    client = TestClient(app)
    yield client, db, tenant_id

    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def seed_data(client):
    """Seed test database with sample invoices and customers."""
    _, db, tenant_id = client

    # Create customers
    customer1_id = "CUST001"
    customer2_id = "CUST002"

    upsert_customer(
        db=db,
        tenant_id=tenant_id,
        qbo_customer_id=customer1_id,
        display_name="Acme Corporation",
        primary_email="billing@acme.com",
    )

    upsert_customer(
        db=db,
        tenant_id=tenant_id,
        qbo_customer_id=customer2_id,
        display_name="Widget Inc",
        primary_email="ar@widget.com",
    )

    # Create invoices
    today = date.today()

    # Invoice 1: High priority (43 days overdue, large balance)
    upsert_invoice(
        db=db,
        tenant_id=tenant_id,
        qbo_invoice_id="INV1032",
        doc_number="1032",
        qbo_customer_id=customer1_id,
        txn_date=today - timedelta(days=60),
        due_date=today - timedelta(days=43),
        total_amt=Decimal("12500.00"),
        balance=Decimal("12500.00"),
        currency="USD",
        status="Sent",
    )

    # Invoice 2: Medium priority (26 days overdue)
    upsert_invoice(
        db=db,
        tenant_id=tenant_id,
        qbo_invoice_id="INV1045",
        doc_number="1045",
        qbo_customer_id=customer2_id,
        txn_date=today - timedelta(days=40),
        due_date=today - timedelta(days=26),
        total_amt=Decimal("8200.00"),
        balance=Decimal("8200.00"),
        currency="USD",
        status="Sent",
    )

    # Invoice 3: Low priority (3 days overdue)
    upsert_invoice(
        db=db,
        tenant_id=tenant_id,
        qbo_invoice_id="INV1058",
        doc_number="1058",
        qbo_customer_id=customer1_id,
        txn_date=today - timedelta(days=15),
        due_date=today - timedelta(days=3),
        total_amt=Decimal("5400.00"),
        balance=Decimal("5400.00"),
        currency="USD",
        status="Sent",
    )

    return tenant_id


class TestChatEndpointBasic:
    """Basic tests for /api/chat endpoint."""

    def test_chat_requires_valid_session_id(self, client):
        """Test that invalid session_id is rejected."""
        test_client, _, _ = client

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": "not-a-uuid",
                "message": "hello",
            },
        )

        assert response.status_code == 400
        assert "valid UUID" in response.json()["detail"]

    def test_chat_requires_message(self, client):
        """Test that empty message is rejected."""
        test_client, _, _ = client

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": str(uuid.uuid4()),
                "message": "",
            },
        )

        assert response.status_code == 422  # Validation error

    def test_chat_basic_structure(self, client, seed_data):
        """Test basic response structure."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "help",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Check response structure
        assert "assistant_message" in data
        assert "chat_items" in data
        assert "artifact" in data
        assert "context" in data

        # Check artifact structure
        assert "type" in data["artifact"]
        assert "title" in data["artifact"]
        assert "payload" in data["artifact"]

        # Check context structure
        assert "selected_invoice_id" in data["context"]
        assert "selected_customer_id" in data["context"]
        assert "last_invoice_list" in data["context"]


class TestChatIntents:
    """Test specific intent handling."""

    def test_top_ar_to_chase_intent(self, client, seed_data):
        """Test TOP_AR_TO_CHASE intent."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "What AR should I chase today?",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should return chat items (invoice list)
        assert len(data["chat_items"]) >= 1
        assert data["chat_items"][0]["type"] == "invoice"

        # Should NOT change artifact (stays none)
        assert data["artifact"]["type"] == "none"

        # Should update context with invoice list
        assert len(data["context"]["last_invoice_list"]) >= 1

    def test_overdue_invoices_intent(self, client, seed_data):
        """Test OVERDUE_INVOICES intent with threshold."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "Show invoices overdue more than 5 days",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should return filtered chat items
        assert len(data["chat_items"]) >= 1

        # All returned invoices should be overdue by 5+ days
        for item in data["chat_items"]:
            assert item["metadata"]["days_past_due"] >= 5

        # Artifact should be none
        assert data["artifact"]["type"] == "none"

    def test_open_invoice_intent(self, client, seed_data):
        """Test OPEN_INVOICE intent."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "open invoice INV1032",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should set artifact to invoice type
        assert data["artifact"]["type"] == "invoice"
        assert data["artifact"]["payload"]["qbo_invoice_id"] == "INV1032"
        assert data["artifact"]["payload"]["doc_number"] == "1032"

        # Should update context with selected invoice
        assert data["context"]["selected_invoice_id"] == "INV1032"

        # Chat items should be empty (artifact only)
        assert len(data["chat_items"]) == 0

    def test_open_invoice_by_position(self, client, seed_data):
        """Test OPEN_INVOICE with list position reference."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        # First, get list of invoices
        response1 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "top ar",
            },
        )

        assert response1.status_code == 200
        data1 = response1.json()
        first_invoice_id = data1["context"]["last_invoice_list"][0]

        # Now open "the first one"
        response2 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "open the first one",
            },
        )

        assert response2.status_code == 200
        data2 = response2.json()

        # Should open the first invoice from the list
        assert data2["artifact"]["type"] == "invoice"
        assert data2["artifact"]["payload"]["qbo_invoice_id"] == first_invoice_id

    def test_draft_email_intent(self, client, seed_data):
        """Test DRAFT_EMAIL intent with context."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        # First, open an invoice
        response1 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "open invoice INV1032",
            },
        )

        assert response1.status_code == 200

        # Now draft email (should use context)
        response2 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "draft reminder email",
            },
        )

        assert response2.status_code == 200
        data2 = response2.json()

        # Should set artifact to email type
        assert data2["artifact"]["type"] == "email"
        assert "subject" in data2["artifact"]["payload"]
        assert "body" in data2["artifact"]["payload"]
        assert "tone" in data2["artifact"]["payload"]
        assert data2["artifact"]["payload"]["invoice_id"] == "INV1032"

    def test_draft_email_without_context_fails(self, client, seed_data):
        """Test DRAFT_EMAIL without prior context."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "draft email",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should return error message
        assert "select an invoice first" in data["assistant_message"].lower()
        assert data["artifact"]["type"] == "none"

    def test_show_pdf_intent(self, client, seed_data):
        """Test SHOW_PDF intent with context."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        # First, open an invoice
        response1 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "open invoice INV1032",
            },
        )

        assert response1.status_code == 200

        # Now show PDF (should use context)
        response2 = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "show pdf",
            },
        )

        assert response2.status_code == 200
        data2 = response2.json()

        # Should set artifact to PDF type
        assert data2["artifact"]["type"] == "pdf"
        assert "url" in data2["artifact"]
        assert "/api/collections/invoices/INV1032/pdf" in data2["artifact"]["url"]
        assert data2["artifact"]["payload"]["invoice_id"] == "INV1032"

    def test_help_intent(self, client, seed_data):
        """Test HELP intent fallback."""
        test_client, _, _ = client
        session_id = str(uuid.uuid4())

        response = test_client.post(
            "/api/chat",
            json={
                "session_id": session_id,
                "message": "hello",
            },
        )

        assert response.status_code == 200
        data = response.json()

        # Should return help message
        assert "help" in data["assistant_message"].lower() or "try" in data["assistant_message"].lower()
        assert data["artifact"]["type"] == "none"


class TestAPIKeyProtection:
    """Test API key enforcement for /api/chat."""

    def test_chat_requires_api_key_when_configured(self, client, seed_data, monkeypatch):
        """Test that API key is required when configured."""
        test_client, _, _ = client

        # Set API_KEY in config
        from app.core import config

        monkeypatch.setattr(config.settings, "API_KEY", "test-api-key-12345")

        # Request without API key should fail
        response = test_client.post(
            "/api/chat",
            json={
                "session_id": str(uuid.uuid4()),
                "message": "hello",
            },
        )

        assert response.status_code == 401
        assert "API key required" in response.json()["detail"]

    def test_chat_accepts_valid_api_key(self, client, seed_data, monkeypatch):
        """Test that valid API key is accepted."""
        test_client, _, _ = client

        # Set API_KEY in config
        from app.core import config

        api_key = "test-api-key-12345"
        monkeypatch.setattr(config.settings, "API_KEY", api_key)

        # Request with valid API key should succeed
        response = test_client.post(
            "/api/chat",
            json={
                "session_id": str(uuid.uuid4()),
                "message": "hello",
            },
            headers={"X-API-Key": api_key},
        )

        assert response.status_code == 200

    def test_chat_rejects_invalid_api_key(self, client, seed_data, monkeypatch):
        """Test that invalid API key is rejected."""
        test_client, _, _ = client

        # Set API_KEY in config
        from app.core import config

        monkeypatch.setattr(config.settings, "API_KEY", "correct-key")

        # Request with wrong API key should fail
        response = test_client.post(
            "/api/chat",
            json={
                "session_id": str(uuid.uuid4()),
                "message": "hello",
            },
            headers={"X-API-Key": "wrong-key"},
        )

        assert response.status_code == 401
        assert "Invalid API key" in response.json()["detail"]
