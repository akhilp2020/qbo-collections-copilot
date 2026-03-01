"""Integration tests for PDF download functionality."""
import shutil
import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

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

# Minimal valid PDF header
MOCK_PDF_CONTENT = b"%PDF-1.4\n%\xE2\xE3\xCF\xD3\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\n%%EOF"


@pytest.fixture
def temp_cache_dir():
    """Create a temporary directory for PDF caching."""
    temp_dir = Path(tempfile.mkdtemp())
    yield temp_dir
    # Cleanup
    shutil.rmtree(temp_dir, ignore_errors=True)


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
    """Setup a connected tenant with test invoice."""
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

    # Add test invoice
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

    # Add test customer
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

    return tenant


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_get_invoice_detail(client, db_session, setup_connection):
    """Test getting invoice detail endpoint."""
    response = client.get("/api/collections/invoices/INV-001")
    assert response.status_code == 200

    data = response.json()
    assert data["qbo_invoice_id"] == "INV-001"
    assert data["doc_number"] == "1001"
    assert data["customer_name"] == "Acme Corp"
    assert data["customer_email"] == "billing@acme.com"
    assert data["balance"] == 1000.00
    assert data["days_past_due"] > 0  # Invoice is overdue
    assert "priority_score" in data
    assert "priority_bucket" in data
    assert "score_reasons" in data
    assert data["qbo_deeplink_url"].startswith("https://app.sandbox.qbo.intuit.com")
    assert data["pdf_download_url"] == "/api/collections/invoices/INV-001/pdf"


@pytest.mark.asyncio
async def test_get_invoice_detail_not_found(client, db_session, setup_connection):
    """Test getting non-existent invoice."""
    response = client.get("/api/collections/invoices/NONEXISTENT")
    assert response.status_code == 404


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_download_pdf_success(client, db_session, setup_connection, respx_mock):
    """Test successful PDF download from QBO."""
    # Mock QBO PDF endpoint
    respx_mock.get("/v3/company/test-realm-123/invoice/INV-001/pdf").mock(
        return_value=httpx.Response(200, content=MOCK_PDF_CONTENT)
    )

    response = client.get("/api/collections/invoices/INV-001/pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "attachment" in response.headers.get("content-disposition", "")
    assert "Invoice_1001.pdf" in response.headers.get("content-disposition", "")
    assert response.content == MOCK_PDF_CONTENT


@pytest.mark.asyncio
async def test_download_pdf_invoice_not_found(client, db_session, setup_connection):
    """Test PDF download for non-existent invoice in our DB."""
    response = client.get("/api/collections/invoices/NONEXISTENT/pdf")
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_download_pdf_qbo_404(client, db_session, setup_connection, respx_mock):
    """Test PDF download when QBO returns 404."""
    # Mock QBO PDF endpoint returning 404
    respx_mock.get("/v3/company/test-realm-123/invoice/INV-001/pdf").mock(
        return_value=httpx.Response(404, json={"error": "Invoice not found"})
    )

    response = client.get("/api/collections/invoices/INV-001/pdf")
    assert response.status_code == 404
    assert "not found in QuickBooks" in response.json()["detail"]


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_download_pdf_with_token_refresh(client, db_session, setup_connection, respx_mock):
    """Test PDF download with automatic token refresh on 401."""

    # Set token as expired
    connection = db_session.query(QBOConnection).filter(QBOConnection.tenant_id == setup_connection.id).first()
    connection.token_expiry = datetime.utcnow() - timedelta(hours=1)
    db_session.commit()

    # Mock token refresh
    respx_mock.post("https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer").mock(
        return_value=httpx.Response(
            200, json={"access_token": "new-access-token", "refresh_token": "new-refresh-token", "expires_in": 3600}
        )
    )

    # Mock PDF endpoint with new token
    respx_mock.get("/v3/company/test-realm-123/invoice/INV-001/pdf").mock(
        return_value=httpx.Response(200, content=MOCK_PDF_CONTENT)
    )

    response = client.get("/api/collections/invoices/INV-001/pdf")
    assert response.status_code == 200
    assert response.content == MOCK_PDF_CONTENT


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_download_pdf_no_connection(client, db_session):
    """Test PDF download when not connected to QBO."""
    from app.db.models import generate_uuid

    # Create tenant without QBO connection
    tenant = Tenant(id=generate_uuid(), name="Unconnected Tenant")
    db_session.add(tenant)
    db_session.commit()

    # Add invoice
    invoice = InvoiceCache(
        id=generate_uuid(),
        tenant_id=tenant.id,
        qbo_invoice_id="INV-999",
        doc_number="9999",
        qbo_customer_id="CUST-999",
        txn_date=date(2026, 1, 1),
        due_date=date(2026, 1, 31),
        total_amt=Decimal("500.00"),
        balance=Decimal("500.00"),
        currency="USD",
        last_synced_at=datetime.utcnow(),
    )
    db_session.add(invoice)
    db_session.commit()

    response = client.get("/api/collections/invoices/INV-999/pdf")
    assert response.status_code == 401
    assert "not connected" in response.json()["detail"].lower()


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_pdf_caching_behavior(client, db_session, setup_connection, respx_mock, temp_cache_dir, monkeypatch):
    """Test PDF caching when enabled."""
    # Enable caching for this test
    from app.api import collections
    from app.storage import LocalFileStore

    # Replace pdf_store with cache enabled
    test_pdf_store = LocalFileStore(base_path=temp_cache_dir, ttl_minutes=60)
    monkeypatch.setattr(collections, "pdf_store", test_pdf_store)

    # Mock QBO PDF endpoint
    pdf_mock = respx_mock.get("/v3/company/test-realm-123/invoice/INV-001/pdf").mock(
        return_value=httpx.Response(200, content=MOCK_PDF_CONTENT)
    )

    # First request - should hit QBO
    response1 = client.get("/api/collections/invoices/INV-001/pdf")
    assert response1.status_code == 200
    assert response1.content == MOCK_PDF_CONTENT
    assert pdf_mock.call_count == 1

    # Second request - should serve from cache (no additional QBO call)
    response2 = client.get("/api/collections/invoices/INV-001/pdf")
    assert response2.status_code == 200
    assert response2.content == MOCK_PDF_CONTENT
    assert pdf_mock.call_count == 1  # Still 1, not incremented

    # Verify cache file exists
    cache_files = list(temp_cache_dir.rglob("*.pdf"))
    assert len(cache_files) == 1


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_pdf_no_caching_by_default(client, db_session, setup_connection, respx_mock, monkeypatch):
    """Test that PDFs are not cached by default (TTL=0)."""
    from app.api import collections
    from app.storage import LocalFileStore

    # Ensure caching is disabled (default)
    test_pdf_store = LocalFileStore(
        base_path=Path("/tmp/test_cache"),
        ttl_minutes=0,  # Disabled
    )
    monkeypatch.setattr(collections, "pdf_store", test_pdf_store)

    # Mock QBO PDF endpoint
    pdf_mock = respx_mock.get("/v3/company/test-realm-123/invoice/INV-001/pdf").mock(
        return_value=httpx.Response(200, content=MOCK_PDF_CONTENT)
    )

    # First request
    response1 = client.get("/api/collections/invoices/INV-001/pdf")
    assert response1.status_code == 200
    assert pdf_mock.call_count == 1

    # Second request - should hit QBO again (no caching)
    response2 = client.get("/api/collections/invoices/INV-001/pdf")
    assert response2.status_code == 200
    assert pdf_mock.call_count == 2  # Incremented
