"""QuickBooks Online API client."""
import asyncio
import random
from typing import AsyncIterator, Optional
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException

from app.core.circuit_breaker import qbo_circuit_breaker
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Maximum invoices to fetch (safety cap)
MAX_INVOICES_TO_FETCH = 2000
MAX_RESULTS_PER_PAGE = 1000


class QBOServiceUnavailable(HTTPException):
    """Raised when QBO service is temporarily unavailable (circuit open)."""

    def __init__(self):
        super().__init__(status_code=503, detail="QuickBooks service temporarily unavailable. Please try again later.")


class QBOClient:
    """QuickBooks Online API client for making authenticated requests."""

    def __init__(self, access_token: str, realm_id: str):
        """Initialize QBO client.

        Args:
            access_token: OAuth access token
            realm_id: QuickBooks company realm ID
        """
        self.access_token = access_token
        self.realm_id = realm_id
        self.base_url = self._get_base_url()

    def _get_base_url(self) -> str:
        """Get base URL based on environment."""
        if settings.INTUIT_ENV == "production":
            return "https://quickbooks.api.intuit.com/v3/company"
        return "https://sandbox-quickbooks.api.intuit.com/v3/company"

    async def _request(self, method: str, endpoint: str, **kwargs) -> dict:
        """Make authenticated request to QBO API with retries and circuit breaker.

        Args:
            method: HTTP method
            endpoint: API endpoint
            **kwargs: Additional arguments for httpx request

        Returns:
            Response JSON

        Raises:
            QBOServiceUnavailable: If circuit breaker is open
            httpx.HTTPError: If request fails after retries
        """
        # Check circuit breaker
        if not qbo_circuit_breaker.is_available():
            logger.warning("Circuit breaker is open, rejecting QBO request")
            raise QBOServiceUnavailable()

        headers = kwargs.pop("headers", {})
        headers.update(
            {
                "Authorization": f"Bearer {self.access_token}",
                "Accept": "application/json",
            }
        )

        url = f"{self.base_url}/{self.realm_id}/{endpoint}"

        # Retry logic with exponential backoff
        max_retries = settings.QBO_MAX_RETRIES
        for attempt in range(max_retries + 1):
            try:
                timeout = httpx.Timeout(
                    write=settings.QBO_READ_TIMEOUT,
                    pool=settings.QBO_CONNECT_TIMEOUT,
                    connect=settings.QBO_CONNECT_TIMEOUT,
                    read=settings.QBO_READ_TIMEOUT,
                )

                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.request(method=method, url=url, headers=headers, **kwargs)
                    response.raise_for_status()

                    # Success - record in circuit breaker
                    qbo_circuit_breaker.record_success()
                    return response.json()

            except httpx.HTTPStatusError as e:
                # Handle rate limiting and server errors with retry
                should_retry = False

                if e.response.status_code == 429:
                    # Rate limited - respect Retry-After header
                    should_retry = True
                    retry_after = e.response.headers.get("Retry-After")
                    if retry_after:
                        try:
                            wait_time = int(retry_after)
                        except ValueError:
                            wait_time = self._calculate_backoff(attempt)
                    else:
                        wait_time = self._calculate_backoff(attempt)

                elif 500 <= e.response.status_code < 600:
                    # Server error - retry with backoff
                    should_retry = True
                    wait_time = self._calculate_backoff(attempt)
                else:
                    # Client error (4xx except 429) - don't retry
                    qbo_circuit_breaker.record_failure()
                    raise

                if should_retry and attempt < max_retries:
                    logger.warning(
                        f"QBO request failed (attempt {attempt + 1}/{max_retries + 1}): {e.response.status_code}, retrying in {wait_time}s",
                        extra={"status_code": e.response.status_code, "attempt": attempt + 1},
                    )
                    await asyncio.sleep(wait_time)
                else:
                    # Max retries exceeded
                    qbo_circuit_breaker.record_failure()
                    logger.error(f"QBO request failed after {max_retries + 1} attempts")
                    raise

            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError) as e:
                # Network/timeout errors - retry with backoff
                if attempt < max_retries:
                    wait_time = self._calculate_backoff(attempt)
                    logger.warning(
                        f"QBO request error (attempt {attempt + 1}/{max_retries + 1}): {type(e).__name__}, retrying in {wait_time}s",
                        extra={"error_type": type(e).__name__, "attempt": attempt + 1},
                    )
                    await asyncio.sleep(wait_time)
                else:
                    qbo_circuit_breaker.record_failure()
                    logger.error(f"QBO request failed after {max_retries + 1} attempts due to {type(e).__name__}")
                    raise

    def _calculate_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff with jitter.

        Args:
            attempt: Current attempt number (0-indexed)

        Returns:
            Wait time in seconds
        """
        # Exponential backoff: 2^attempt seconds with jitter
        base_wait = min(2**attempt, 30)  # Cap at 30 seconds
        jitter = random.uniform(0, 0.3 * base_wait)  # Add up to 30% jitter
        return base_wait + jitter

    async def get_company_info(self) -> dict:
        """Get company information.

        Returns:
            Company info dictionary
        """
        return await self._request("GET", "companyinfo/1")

    async def query_invoices_open(self) -> list[dict]:
        """Query all open invoices (Balance > 0) with pagination.

        Returns:
            List of invoice dictionaries

        Raises:
            httpx.HTTPError: If request fails
        """
        invoices = []
        start_position = 1

        while len(invoices) < MAX_INVOICES_TO_FETCH:
            # Build query - QBO uses SQL-like syntax
            query = f"SELECT * FROM Invoice WHERE Balance > '0' STARTPOSITION {start_position} MAXRESULTS {MAX_RESULTS_PER_PAGE}"

            try:
                response = await self._request("GET", f"query?{urlencode({'query': query})}")

                query_response = response.get("QueryResponse", {})
                batch = query_response.get("Invoice", [])

                if not batch:
                    # No more results
                    break

                invoices.extend(batch)
                logger.info(f"Fetched {len(batch)} invoices (total: {len(invoices)})")

                # Check if there are more results
                max_results = query_response.get("maxResults", 0)
                if len(batch) < max_results or len(batch) < MAX_RESULTS_PER_PAGE:
                    # Last page
                    break

                start_position += len(batch)

            except httpx.HTTPError as e:
                logger.error(f"Failed to fetch invoices at position {start_position}: {e}")
                raise

        logger.info(f"Total invoices fetched: {len(invoices)}")
        return invoices

    async def get_customers_by_ids(self, customer_ids: list[str]) -> dict[str, dict]:
        """Fetch customers by IDs with concurrency control.

        Args:
            customer_ids: List of QuickBooks customer IDs

        Returns:
            Dictionary mapping customer_id -> customer data

        Raises:
            httpx.HTTPError: If requests fail
        """
        if not customer_ids:
            return {}

        customers = {}
        semaphore = asyncio.Semaphore(5)  # Limit to 5 concurrent requests

        async def fetch_customer(customer_id: str) -> tuple[str, Optional[dict]]:
            """Fetch a single customer with rate limiting."""
            async with semaphore:
                try:
                    response = await self._request("GET", f"customer/{customer_id}")
                    customer = response.get("Customer")
                    return (customer_id, customer)
                except httpx.HTTPError as e:
                    logger.error(f"Failed to fetch customer {customer_id}: {e}")
                    return (customer_id, None)

        # Fetch all customers concurrently (but limited by semaphore)
        tasks = [fetch_customer(cid) for cid in customer_ids]
        results = await asyncio.gather(*tasks)

        # Build result dictionary
        for customer_id, customer_data in results:
            if customer_data:
                customers[customer_id] = customer_data

        logger.info(f"Fetched {len(customers)}/{len(customer_ids)} customers")
        return customers

    async def fetch_invoice_pdf(self, invoice_id: str) -> AsyncIterator[bytes]:
        """Fetch invoice PDF from QuickBooks with streaming support.

        Args:
            invoice_id: QuickBooks invoice ID

        Yields:
            PDF data chunks

        Raises:
            httpx.HTTPStatusError: If request fails (401, 404, etc.)
        """
        # QBO PDF endpoint: /v3/company/{realmId}/invoice/{invoiceId}/pdf
        url = f"{self.base_url}/{self.realm_id}/invoice/{invoice_id}/pdf"

        headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/pdf",
        }

        logger.info(f"Fetching PDF for invoice {invoice_id}")

        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream("GET", url, headers=headers) as response:
                # Raise for status codes (401, 404, etc.)
                response.raise_for_status()

                # Stream PDF chunks
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    yield chunk

        logger.info(f"Successfully streamed PDF for invoice {invoice_id}")
