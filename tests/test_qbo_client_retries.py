"""Tests for QBO client retry and circuit-breaker behavior."""

import httpx
import pytest

from app.core.circuit_breaker import qbo_circuit_breaker
from app.core.config import settings
from app.integrations.qbo.client import QBOClient, QBOServiceUnavailable


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_retry_on_429_then_success(respx_mock):
    """Retry once on 429 and succeed when next response is 200."""
    original_retries = settings.QBO_MAX_RETRIES
    settings.QBO_MAX_RETRIES = 1
    qbo_circuit_breaker.record_success()

    try:
        route = respx_mock.get("/v3/company/test-realm-123/query").mock(
            side_effect=[
                httpx.Response(429, headers={"Retry-After": "0"}),
                httpx.Response(
                    200,
                    json={
                        "QueryResponse": {
                            "Invoice": [{"Id": "INV-1", "Balance": 100.0}],
                            "maxResults": 1,
                        }
                    },
                ),
            ]
        )

        client = QBOClient(access_token="token", realm_id="test-realm-123")
        invoices = await client.query_invoices_open()

        assert len(invoices) == 1
        assert route.call_count == 2
    finally:
        settings.QBO_MAX_RETRIES = original_retries
        qbo_circuit_breaker.record_success()


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_retry_on_500_then_success(respx_mock):
    """Retry once on 500 and succeed when next response is 200."""
    original_retries = settings.QBO_MAX_RETRIES
    settings.QBO_MAX_RETRIES = 1
    qbo_circuit_breaker.record_success()

    try:
        route = respx_mock.get("/v3/company/test-realm-123/query").mock(
            side_effect=[
                httpx.Response(500),
                httpx.Response(
                    200,
                    json={
                        "QueryResponse": {
                            "Invoice": [{"Id": "INV-2", "Balance": 50.0}],
                            "maxResults": 1,
                        }
                    },
                ),
            ]
        )

        client = QBOClient(access_token="token", realm_id="test-realm-123")
        invoices = await client.query_invoices_open()

        assert len(invoices) == 1
        assert route.call_count == 2
    finally:
        settings.QBO_MAX_RETRIES = original_retries
        qbo_circuit_breaker.record_success()


@pytest.mark.respx(base_url="https://sandbox-quickbooks.api.intuit.com")
@pytest.mark.asyncio
async def test_circuit_breaker_returns_503_after_failures(respx_mock):
    """Open circuit after failure threshold and return 503 on next call."""
    original_retries = settings.QBO_MAX_RETRIES
    original_threshold = qbo_circuit_breaker.failure_threshold
    settings.QBO_MAX_RETRIES = 0
    qbo_circuit_breaker.failure_threshold = 1
    qbo_circuit_breaker.record_success()

    try:
        route = respx_mock.get("/v3/company/test-realm-123/companyinfo/1").mock(return_value=httpx.Response(500))

        client = QBOClient(access_token="token", realm_id="test-realm-123")

        with pytest.raises(httpx.HTTPStatusError):
            await client.get_company_info()

        with pytest.raises(QBOServiceUnavailable) as exc_info:
            await client.get_company_info()

        assert exc_info.value.status_code == 503
        assert route.call_count == 1
    finally:
        settings.QBO_MAX_RETRIES = original_retries
        qbo_circuit_breaker.failure_threshold = original_threshold
        qbo_circuit_breaker.record_success()
