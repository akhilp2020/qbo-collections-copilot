"""Integration tests for QBO sync with mocked API."""
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, CustomerCache, InvoiceCache, QBOConnection, Tenant
from app.db.session import get_db
from app.main import app
from app.security.crypto import encrypt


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
def setup_connection(db_session):
    """Setup a connected tenant."""
    from app.db.models import generate_uuid

    settings.APP_ENCRYPTION_KEY = "test-key-32-characters-minimum-length"
    settings.API_KEY = ""  # Disable API key protection for integration tests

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

    return tenant


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_sync_flow(client, db_session, setup_connection, respx_mock):
    """Test full sync flow with mocked QBO API."""
    # Mock QBO invoice query - page 1
    mock_invoices_page1 = {
        "QueryResponse": {
            "Invoice": [
                {
                    "Id": "INV-001",
                    "DocNumber": "1001",
                    "CustomerRef": {"value": "CUST-001"},
                    "TxnDate": "2026-01-15",
                    "DueDate": "2026-02-15",
                    "TotalAmt": 1000.00,
                    "Balance": 1000.00,
                    "CurrencyRef": {"value": "USD"},
                },
                {
                    "Id": "INV-002",
                    "DocNumber": "1002",
                    "CustomerRef": {"value": "CUST-002"},
                    "TxnDate": "2026-01-20",
                    "DueDate": "2026-01-25",
                    "TotalAmt": 500.00,
                    "Balance": 500.00,
                },
            ],
            "maxResults": 2,
        }
    }

    respx_mock.get("/v3/company/test-realm-123/query").mock(return_value=httpx.Response(200, json=mock_invoices_page1))

    # Mock customer fetches
    mock_customer_1 = {
        "Customer": {"Id": "CUST-001", "DisplayName": "Acme Corp", "PrimaryEmailAddr": {"Address": "billing@acme.com"}}
    }

    mock_customer_2 = {
        "Customer": {"Id": "CUST-002", "DisplayName": "Beta LLC", "PrimaryEmailAddr": {"Address": "ap@beta.com"}}
    }

    respx_mock.get("/v3/company/test-realm-123/customer/CUST-001").mock(
        return_value=httpx.Response(200, json=mock_customer_1)
    )
    respx_mock.get("/v3/company/test-realm-123/customer/CUST-002").mock(
        return_value=httpx.Response(200, json=mock_customer_2)
    )

    # Call sync endpoint
    response = client.post("/api/qbo/sync")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "synced"
    assert data["invoices_upserted"] == 2
    assert data["customers_upserted"] == 2

    # Verify data was stored
    invoices = db_session.query(InvoiceCache).all()
    assert len(invoices) == 2

    customers = db_session.query(CustomerCache).all()
    assert len(customers) == 2


def test_get_invoices_with_scoring(client, db_session, setup_connection):
    """Test getting invoices with priority scoring."""
    from datetime import date
    from decimal import Decimal

    from app.db.models import generate_uuid

    tenant = setup_connection

    # Create test invoice
    invoice = InvoiceCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_invoice_id="INV-001",
        doc_number="1001",
        qbo_customer_id="CUST-001",
        txn_date=date(2026, 1, 1),
        due_date=date(2026, 1, 31),
        total_amt=Decimal("1000.00"),
        balance=Decimal("1000.00"),
        currency="USD",
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(invoice)

    # Create test customer
    customer = CustomerCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_customer_id="CUST-001",
        display_name="Acme Corp",
        primary_email="billing@acme.com",
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(customer)
    db_session.commit()

    # Get invoices
    response = client.get("/api/collections/invoices")
    assert response.status_code == 200

    data = response.json()
    assert data["count"] == 1
    assert len(data["invoices"]) == 1

    invoice_data = data["invoices"][0]
    assert invoice_data["invoice_id"] == "INV-001"
    assert "priority_score" in invoice_data
    assert "priority_bucket" in invoice_data
    assert "score_reasons" in invoice_data
    assert isinstance(invoice_data["score_reasons"], list)


def test_get_customers(client, db_session, setup_connection):
    """Test getting customers with aggregates."""
    from app.db.models import generate_uuid

    tenant = setup_connection

    customer = CustomerCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_customer_id="CUST-001",
        display_name="Acme Corp",
        primary_email="billing@acme.com",
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(customer)
    db_session.commit()

    response = client.get("/api/collections/customers")
    assert response.status_code == 200

    data = response.json()
    assert data["count"] == 1
    assert len(data["customers"]) == 1

    customer_data = data["customers"][0]
    assert customer_data["qbo_customer_id"] == "CUST-001"
    assert customer_data["display_name"] == "Acme Corp"
    assert "total_open_balance" in customer_data
    assert "open_invoice_count" in customer_data
