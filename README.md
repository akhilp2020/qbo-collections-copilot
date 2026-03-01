# QBO Collections Copilot - Backend

Backend for QBO Collections Copilot (Milestone 4 - Invoice PDF Download + Detail View).

## Features

- FastAPI application with health and readiness endpoints
- QuickBooks Online OAuth2 integration with Intuit sandbox/production
- Encrypted token storage using Fernet (AES)
- Invoice & customer synchronization from QBO
- Deterministic collections priority scoring
- AR Dashboard API with priority buckets
- Token refresh with automatic expiry handling
- **NEW (M4): Invoice PDF download with streaming support**
- **NEW (M4): Invoice detail endpoint with scoring and QBO deeplink**
- **NEW (M4): Optional PDF caching with configurable TTL**
- SQLAlchemy 2.0 with SQLite database
- Alembic database migrations
- Docker and Docker Compose support
- Poetry for dependency management
- Comprehensive test suite with mocked endpoints

## Database Schema

### Tables

1. **tenants**: Store tenant information
   - id (UUID, primary key)
   - name (string)
   - created_at (datetime)

2. **qbo_connections**: QuickBooks Online connection data
   - id (UUID, primary key)
   - tenant_id (foreign key → tenants.id)
   - realm_id (string, nullable)
   - encrypted_refresh_token (text, nullable)
   - encrypted_access_token (text, nullable)
   - token_expiry (datetime, nullable)
   - created_at (datetime)

3. **settings**: Tenant settings
   - id (UUID, primary key)
   - tenant_id (foreign key → tenants.id)
   - json_blob (text)
   - created_at (datetime)

4. **oauth_states**: OAuth CSRF state tracking
   - id (UUID, primary key)
   - tenant_id (foreign key → tenants.id, nullable)
   - state (string, unique)
   - expires_at (datetime)
   - created_at (datetime)
   - used_at (datetime, nullable)

5. **invoice_cache**: Cached QuickBooks invoice data (M3)
   - id (UUID, primary key)
   - tenant_id (foreign key → tenants.id)
   - qbo_invoice_id (string, unique per tenant)
   - doc_number (string, nullable)
   - qbo_customer_id (string)
   - txn_date (date)
   - due_date (date, nullable)
   - total_amt (decimal 18,2)
   - balance (decimal 18,2)
   - currency (string, default "USD")
   - last_synced_at (datetime)
   - created_at (datetime)

6. **customer_cache**: Cached QuickBooks customer data (M3)
   - id (UUID, primary key)
   - tenant_id (foreign key → tenants.id)
   - qbo_customer_id (string, unique per tenant)
   - display_name (string)
   - primary_email (string, nullable)
   - last_synced_at (datetime)
   - created_at (datetime)

## Quick Start with Docker

### Prerequisites for OAuth Testing

Before testing OAuth, you need Intuit developer credentials:

1. **Create Intuit Developer Account**: Go to https://developer.intuit.com/
2. **Create an App** in the Intuit Developer Dashboard
3. **Get Credentials**: Copy your Client ID and Client Secret
4. **Set Redirect URI** in Intuit dashboard: `http://localhost:8000/api/auth/qbo/callback`
   - For production or ngrok: Use your public URL

### Setup

1. **Create .env file from example:**
   ```bash
   cd qbo-collections-copilot
   cp .env.example .env
   ```

2. **Edit .env with your credentials:**
   ```bash
   # Required - Generate a strong encryption key (32+ characters)
   APP_ENCRYPTION_KEY=your-very-secure-encryption-key-at-least-32-characters-long

   # Required - Your Intuit developer credentials
   INTUIT_CLIENT_ID=your-client-id-from-intuit
   INTUIT_CLIENT_SECRET=your-client-secret-from-intuit
   INTUIT_REDIRECT_URL=http://localhost:8000/api/auth/qbo/callback
   INTUIT_ENV=sandbox
   ```

3. **Build and start:**
   ```bash
   docker compose up --build
   ```

4. **Run migrations:**
   ```bash
   docker compose exec api alembic upgrade head
   ```

5. **Test health endpoint:**
   ```bash
   curl http://localhost:8000/health
   ```

## Testing QuickBooks OAuth Flow (Milestone 2)

### Step-by-Step Manual OAuth Test

1. **Start the OAuth flow** by opening your browser to:
   ```
   http://localhost:8000/api/auth/qbo/start
   ```

2. **You will be redirected to Intuit**:
   - Log in with your Intuit developer account
   - Select a sandbox company (or create one)
   - Click "Authorize" to grant permissions

3. **After authorization**, you'll be redirected back to the callback endpoint
   - You should see JSON response:
     ```json
     {
       "status": "connected",
       "realm_id": "1234567890",
       "expires_at": "2026-02-26T12:00:00"
     }
     ```

4. **Check connection status:**
   ```bash
   curl http://localhost:8000/api/qbo/connection
   ```

   Expected response:
   ```json
   {
     "connected": true,
     "realm_id": "1234567890",
     "expires_at": "2026-02-26T12:00:00",
     "last_connected_at": "2026-02-26T11:00:00"
   }
   ```

5. **Disconnect (clear tokens):**
   ```bash
   curl -X POST http://localhost:8000/api/qbo/disconnect
   ```

   Expected response:
   ```json
   {
     "status": "disconnected"
   }
   ```

6. **Verify disconnection:**
   ```bash
   curl http://localhost:8000/api/qbo/connection
   ```

   Expected response:
   ```json
   {
     "connected": false,
     "realm_id": null,
     "expires_at": null,
     "last_connected_at": null
   }
   ```

### Optional: Using ngrok for HTTPS (if required by Intuit)

Some OAuth flows may require HTTPS. Use ngrok for local testing:

1. **Install ngrok**: https://ngrok.com/download

2. **Start ngrok tunnel:**
   ```bash
   ngrok http 8000
   ```

3. **Update your .env** with the ngrok URL:
   ```bash
   INTUIT_REDIRECT_URL=https://your-ngrok-url.ngrok.io/api/auth/qbo/callback
   APP_BASE_URL=https://your-ngrok-url.ngrok.io
   ```

4. **Update Intuit Developer Dashboard** with the same ngrok redirect URI

5. **Restart the application** and test OAuth flow using the ngrok URL

## Testing Invoice Sync and Collections (Milestone 3)

### Prerequisites

1. **Complete OAuth flow first** (see "Testing QuickBooks OAuth Flow" above)
2. Ensure you have an active QBO connection with a sandbox company
3. Recommended: Add some test invoices in your QuickBooks sandbox company

### Step-by-Step Manual Sync & Dashboard Test

#### 1. Sync Data from QuickBooks

Trigger a full synchronization of invoices and customers:

```bash
curl -X POST http://localhost:8000/api/qbo/sync
```

**Expected response:**
```json
{
  "status": "synced",
  "invoices_upserted": 42,
  "customers_upserted": 15,
  "synced_at": "2026-02-26T12:00:00.123456"
}
```

**What happens during sync:**
- Fetches all open invoices (Balance > 0) from QuickBooks
- Fetches customer details for each invoice
- Stores/updates data in local cache tables
- Automatically refreshes OAuth token if needed (5-minute buffer before expiry)

#### 2. Get Invoices with Priority Scoring

Retrieve all invoices with calculated priority scores:

```bash
curl "http://localhost:8000/api/collections/invoices"
```

**Filter for overdue invoices only:**
```bash
curl "http://localhost:8000/api/collections/invoices?overdue_only=true"
```

**Filter by minimum balance:**
```bash
curl "http://localhost:8000/api/collections/invoices?min_balance=1000"
```

**Pagination:**
```bash
curl "http://localhost:8000/api/collections/invoices?limit=50&offset=0"
```

**Sort options:**
```bash
# Sort by priority (default)
curl "http://localhost:8000/api/collections/invoices?sort=priority_desc"

# Sort by due date
curl "http://localhost:8000/api/collections/invoices?sort=due_date"

# Sort by balance
curl "http://localhost:8000/api/collections/invoices?sort=balance"
```

**Expected response:**
```json
{
  "invoices": [
    {
      "invoice_id": "123",
      "doc_number": "INV-1001",
      "customer_id": "456",
      "customer_name": "Acme Corp",
      "customer_email": "billing@acme.com",
      "txn_date": "2026-01-15",
      "due_date": "2026-01-31",
      "total_amt": 5000.00,
      "balance": 5000.00,
      "currency": "USD",
      "days_overdue": 26,
      "priority_score": 81,
      "priority_bucket": "critical",
      "score_reasons": [
        "Overdue by 26 days (+15.6 points)",
        "High balance (+25.0 points)",
        "Multiple invoices for customer (+10.0 points)",
        "High total customer balance (+10.0 points)"
      ],
      "open_invoice_count_for_customer": 3,
      "total_open_balance_for_customer": 12500.00
    }
  ],
  "count": 1,
  "limit": 100,
  "offset": 0
}
```

#### 3. Get Customers with AR Aggregates

Retrieve all customers with aggregated AR data:

```bash
curl "http://localhost:8000/api/collections/customers"
```

**Expected response:**
```json
{
  "customers": [
    {
      "qbo_customer_id": "456",
      "display_name": "Acme Corp",
      "primary_email": "billing@acme.com",
      "open_invoice_count": 3,
      "total_open_balance": 12500.00,
      "oldest_invoice_date": "2026-01-10",
      "last_synced_at": "2026-02-26T12:00:00.123456"
    }
  ],
  "count": 1,
  "limit": 100,
  "offset": 0
}
```

### Priority Scoring Explained

The priority score (0-100) is calculated using this deterministic formula:

**Components:**
1. **Overdue Component** (max 54 points): `min(days_past_due, 90) * 0.6`
   - More overdue = higher priority
   - Capped at 90 days

2. **Balance Component** (max 25 points): `min(log10(balance + 1) * 25, 25)`
   - Larger balances = higher priority
   - Logarithmic scaling for fairness

3. **Multi-Invoice Bonus** (+10 points): Applied if customer has 2+ open invoices
   - Indicates pattern of non-payment

4. **High Customer Balance Bonus** (+10 points): Applied if customer's total open balance ≥ $5,000
   - Prioritizes high-value customers

5. **Recent Invoice Penalty** (-10 points): Applied if invoice is less than 7 days old
   - Avoids pestering customers too early

**Final Score:** `clamp(round(sum of components), 0, 100)`

**Priority Buckets:**
- **Critical (80-100)**: Immediate action required
- **High (60-79)**: High priority for follow-up
- **Medium (40-59)**: Standard follow-up
- **Low (0-39)**: Monitor only

### Running Automated Tests

Run all Milestone 3 tests with mocked QBO API:

```bash
poetry run pytest tests/test_scoring.py -v
poetry run pytest tests/test_sync_integration.py -v
```

Run all tests:
```bash
poetry run pytest -v
```

## Testing Invoice PDF Download (Milestone 4)

### Prerequisites

1. **Complete OAuth flow** (Milestone 2)
2. **Run sync** (Milestone 3) to populate invoice cache
3. Ensure you have at least one invoice in your QBO sandbox

### Step-by-Step Manual PDF Test

#### 1. List Invoices and Pick One

Get a list of invoices with their IDs:

```bash
curl "http://localhost:8000/api/collections/invoices?limit=5"
```

Pick a `qbo_invoice_id` from the response (e.g., `"123"`).

#### 2. Get Invoice Detail

Get detailed information for a single invoice:

```bash
curl "http://localhost:8000/api/collections/invoices/123"
```

**Expected response:**
```json
{
  "qbo_invoice_id": "123",
  "doc_number": "1001",
  "customer_id": "456",
  "customer_name": "Acme Corp",
  "customer_email": "billing@acme.com",
  "txn_date": "2026-01-15",
  "due_date": "2026-02-15",
  "total_amt": 1000.00,
  "balance": 1000.00,
  "currency": "USD",
  "days_past_due": 11,
  "priority_score": 75,
  "priority_bucket": "high",
  "score_reasons": [
    "Overdue by 11 days (+6.6 points)",
    "High balance (+25.0 points)"
  ],
  "qbo_deeplink_url": "https://app.sandbox.qbo.intuit.com/app/invoice?txnId=123",
  "pdf_download_url": "/api/collections/invoices/123/pdf",
  "last_synced_at": "2026-02-26T12:00:00"
}
```

**Key fields:**
- `qbo_deeplink_url`: Opens the invoice in QuickBooks Online
- `pdf_download_url`: Endpoint to download the PDF

#### 3. Download Invoice PDF

Download the PDF for the invoice:

```bash
curl -L -o invoice_123.pdf "http://localhost:8000/api/collections/invoices/123/pdf"
```

**What happens:**
- Backend verifies invoice exists in local cache
- Checks for cached PDF (if caching is enabled)
- If not cached, fetches PDF from QuickBooks with streaming
- Automatically refreshes OAuth token if needed
- Streams PDF to client with proper headers
- Optionally caches PDF for future requests (if TTL > 0)

**Verify the PDF:**
```bash
# Check file size
ls -lh invoice_123.pdf

# Open the PDF (macOS)
open invoice_123.pdf

# Open the PDF (Linux)
xdg-open invoice_123.pdf
```

#### 4. Test PDF Caching (Optional)

Enable PDF caching by setting the environment variable:

```bash
# In your .env file:
PDF_CACHE_TTL_MINUTES=60
```

Restart the application:
```bash
docker compose up --build
```

**First request** - fetches from QBO and caches:
```bash
curl -L -o invoice_first.pdf "http://localhost:8000/api/collections/invoices/123/pdf"
```

**Second request** - serves from cache (much faster):
```bash
curl -L -o invoice_cached.pdf "http://localhost:8000/api/collections/invoices/123/pdf"
```

**Cache location:**
- PDFs are stored in `/data/pdf_cache/{tenant_id}/{invoice_id}.pdf`
- Cache files expire after `PDF_CACHE_TTL_MINUTES`
- Expired files are automatically cleaned up

**Disable caching** (default):
```bash
PDF_CACHE_TTL_MINUTES=0
```

### Error Scenarios

#### Invoice Not Found in Local Cache
```bash
curl "http://localhost:8000/api/collections/invoices/NONEXISTENT/pdf"
```
**Response:** 404 with message `"Invoice NONEXISTENT not found"`

#### Not Connected to QuickBooks
If you haven't completed OAuth or disconnected:
```bash
curl "http://localhost:8000/api/collections/invoices/123/pdf"
```
**Response:** 401 with message `"Not connected to QuickBooks"`

#### PDF Not Available in QBO
If the invoice exists locally but QBO returns 404:
**Response:** 404 with message `"PDF not found in QuickBooks for invoice 123"`

### Running Automated PDF Tests

Run all Milestone 4 tests with mocked QBO PDF endpoint:

```bash
poetry run pytest tests/test_pdf_integration.py -v
```

**Tests include:**
- Invoice detail endpoint
- Successful PDF download
- PDF streaming from QBO
- Token refresh during PDF fetch
- 404 handling (invoice not found)
- 401 handling (not connected)
- QBO 404 handling (PDF not available)
- PDF caching behavior (cache hit/miss)
- No caching by default (TTL=0)

Run all tests:
```bash
poetry run pytest -v
```

## Local Development

### Prerequisites

- Python 3.11+
- Poetry

### Setup

1. **Install dependencies:**
   ```bash
   cd qbo-collections-copilot
   poetry install
   ```

2. **Create .env file:**
   ```bash
   cp .env.example .env
   # Edit .env with your Intuit credentials and encryption key
   ```

3. **Run database migrations:**
   ```bash
   poetry run alembic upgrade head
   ```

4. **Start the application:**
   ```bash
   poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

5. **Run tests:**
   ```bash
   poetry run pytest
   ```

6. **Run tests with verbose output:**
   ```bash
   poetry run pytest -v
   ```

7. **Run specific test file:**
   ```bash
   poetry run pytest tests/test_integration_oauth.py -v
   ```

## Configuration

Configuration is managed via environment variables (see `.env.example`):

### Basic Settings
- `APP_NAME`: Application name (default: "qbo-collections-copilot")
- `APP_VERSION`: Application version (default: "0.1.0")
- `APP_ENV`: Environment (default: "dev")
- `LOG_LEVEL`: Logging level (default: "INFO")
- `DB_URL`: Database URL (default: "sqlite:////data/app.db")
- `SESSION_SECRET`: Session secret (default: "change-me") - **⚠️ CHANGE THIS IN PRODUCTION!**
- `APP_BASE_URL`: Base URL for the application (default: "http://localhost:8000")

### Encryption (Required for Milestone 2)
- `APP_ENCRYPTION_KEY`: **REQUIRED** - Encryption key for tokens (minimum 32 characters)
  - Example: `openssl rand -base64 32` to generate

### QuickBooks OAuth (Required for Milestone 2)
- `INTUIT_CLIENT_ID`: **REQUIRED** - Your Intuit app Client ID
- `INTUIT_CLIENT_SECRET`: **REQUIRED** - Your Intuit app Client Secret
- `INTUIT_REDIRECT_URL`: OAuth callback URL (default: "http://localhost:8000/api/auth/qbo/callback")
- `INTUIT_ENV`: Intuit environment - "sandbox" or "production" (default: "sandbox")
- `INTUIT_SCOPES`: OAuth scopes (default: "com.intuit.quickbooks.accounting")

### Tenant
- `TENANT_NAME`: Default tenant name (default: "Default Tenant")

### PDF Caching (Milestone 4 - Optional)
- `PDF_CACHE_TTL_MINUTES`: **OPTIONAL** - PDF cache TTL in minutes (default: 0 = no caching)
  - Set to 0 to disable caching (stream-through only)
  - Set to > 0 to cache PDFs for N minutes (e.g., 60 for 1 hour)
  - Cached PDFs stored in `/data/pdf_cache/{tenant_id}/{invoice_id}.pdf`
  - Expired files are cleaned up automatically

## API Endpoints

### Health Endpoints

#### GET /health

Health check endpoint.

**Response:**
```json
{
  "status": "ok",
  "service": "qbo-collections-copilot",
  "version": "0.1.0"
}
```

#### GET /ready

Readiness check endpoint - verifies database connectivity.

**Response (success):**
```json
{
  "status": "ready"
}
```

**Response (failure):**
```json
{
  "status": "not_ready",
  "error": "error message"
}
```

### QuickBooks OAuth Endpoints (Milestone 2)

#### GET /api/auth/qbo/start

Start QuickBooks OAuth flow. Redirects to Intuit authorization page.

**Response:** 307 redirect to Intuit OAuth page

**Note:** Open this in a browser, not via curl

#### GET /api/auth/qbo/callback

OAuth callback endpoint (called by Intuit after authorization).

**Query Parameters:**
- `code`: Authorization code
- `state`: CSRF state token
- `realmId`: QuickBooks company realm ID

**Response (success):**
```json
{
  "status": "connected",
  "realm_id": "1234567890",
  "expires_at": "2026-02-26T12:00:00"
}
```

**Response (failure):**
- 400 Bad Request - Invalid/expired state
- 502 Bad Gateway - Token exchange failed

### QuickBooks Connection Management (Milestone 2)

#### GET /api/qbo/connection

Get current QuickBooks connection status.

**Response (connected):**
```json
{
  "connected": true,
  "realm_id": "1234567890",
  "expires_at": "2026-02-26T12:00:00",
  "last_connected_at": "2026-02-26T11:00:00"
}
```

**Response (not connected):**
```json
{
  "connected": false,
  "realm_id": null,
  "expires_at": null,
  "last_connected_at": null
}
```

#### POST /api/qbo/disconnect

Disconnect QuickBooks connection (clear tokens).

**Response:**
```json
{
  "status": "disconnected"
}
```

### QuickBooks Sync Endpoint (Milestone 3)

#### POST /api/qbo/sync

Synchronize invoices and customers from QuickBooks.

**Prerequisites:** Active QBO connection (complete OAuth flow first)

**Response (success):**
```json
{
  "status": "synced",
  "invoices_upserted": 42,
  "customers_upserted": 15,
  "synced_at": "2026-02-26T12:00:00"
}
```

**Response (failure):**
- 400 Bad Request - No active QBO connection
- 500 Internal Server Error - Sync failed

### Collections Dashboard Endpoints (Milestone 3)

#### GET /api/collections/invoices

Get invoices for collections with priority scoring.

**Query Parameters:**
- `overdue_only` (bool, default: false) - Filter for overdue invoices only
- `min_balance` (float, default: 0) - Minimum balance filter
- `limit` (int, default: 100, max: 1000) - Number of results
- `offset` (int, default: 0) - Pagination offset
- `sort` (string, default: "priority_desc") - Sort order: priority_desc, due_date, balance

**Response:**
```json
{
  "invoices": [
    {
      "invoice_id": "INV-001",
      "doc_number": "1001",
      "customer_id": "CUST-001",
      "customer_name": "Acme Corp",
      "customer_email": "billing@acme.com",
      "txn_date": "2026-01-15",
      "due_date": "2026-02-15",
      "total_amt": 1000.00,
      "balance": 1000.00,
      "currency": "USD",
      "days_overdue": 11,
      "priority_score": 75,
      "priority_bucket": "high",
      "score_reasons": [
        "Overdue by 11 days (+6.6 points)",
        "High balance (+25.0 points)",
        "Multiple invoices for customer (+10.0 points)"
      ],
      "open_invoice_count_for_customer": 3,
      "total_open_balance_for_customer": 5500.00
    }
  ],
  "count": 1,
  "limit": 100,
  "offset": 0
}
```

**Priority Buckets:**
- critical: 80-100 points
- high: 60-79 points
- medium: 40-59 points
- low: 0-39 points

#### GET /api/collections/customers

Get customers with aggregated AR data.

**Query Parameters:**
- `limit` (int, default: 100, max: 1000) - Number of results
- `offset` (int, default: 0) - Pagination offset

**Response:**
```json
{
  "customers": [
    {
      "qbo_customer_id": "CUST-001",
      "display_name": "Acme Corp",
      "primary_email": "billing@acme.com",
      "open_invoice_count": 3,
      "total_open_balance": 5500.00,
      "oldest_invoice_date": "2026-01-10",
      "last_synced_at": "2026-02-26T12:00:00"
    }
  ],
  "count": 1,
  "limit": 100,
  "offset": 0
}
```

### Invoice Detail and PDF Endpoints (Milestone 4)

#### GET /api/collections/invoices/{qbo_invoice_id}

Get detailed information for a single invoice including scoring and PDF URL.

**Path Parameters:**
- `qbo_invoice_id` (string) - QuickBooks invoice ID

**Response (success):**
```json
{
  "qbo_invoice_id": "123",
  "doc_number": "1001",
  "customer_id": "456",
  "customer_name": "Acme Corp",
  "customer_email": "billing@acme.com",
  "txn_date": "2026-01-15",
  "due_date": "2026-02-15",
  "total_amt": 1000.00,
  "balance": 1000.00,
  "currency": "USD",
  "days_past_due": 11,
  "priority_score": 75,
  "priority_bucket": "high",
  "score_reasons": [
    "Overdue by 11 days (+6.6 points)",
    "High balance (+25.0 points)"
  ],
  "qbo_deeplink_url": "https://app.sandbox.qbo.intuit.com/app/invoice?txnId=123",
  "pdf_download_url": "/api/collections/invoices/123/pdf",
  "last_synced_at": "2026-02-26T12:00:00"
}
```

**Response (failure):**
- 404 Not Found - Invoice not found in local cache
- 500 Internal Server Error - Failed to get invoice

#### GET /api/collections/invoices/{qbo_invoice_id}/pdf

Download invoice PDF from QuickBooks with streaming support.

**Path Parameters:**
- `qbo_invoice_id` (string) - QuickBooks invoice ID

**Response (success):**
- Content-Type: `application/pdf`
- Content-Disposition: `attachment; filename="Invoice_{doc_number}.pdf"`
- Body: PDF file bytes (streamed)

**Behavior:**
- Verifies invoice exists in local cache
- Checks for cached PDF (if `PDF_CACHE_TTL_MINUTES` > 0)
- Fetches from QuickBooks if not cached
- Automatically refreshes OAuth token if needed
- Streams PDF to client
- Optionally caches for future requests

**Response (failure):**
- 404 Not Found - Invoice not found in local cache or QBO
- 401 Unauthorized - Not connected to QuickBooks or auth failed
- 502 Bad Gateway - QuickBooks API error

## Project Structure

```
.
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI application
│   ├── core/
│   │   ├── config.py                # Configuration with OAuth and PDF settings
│   │   └── logging.py               # Logging setup
│   ├── db/
│   │   ├── models.py                # SQLAlchemy models (Tenant, QBOConnection, OAuthState, InvoiceCache, CustomerCache)
│   │   ├── session.py               # Database session
│   │   └── crud.py                  # CRUD operations (M3)
│   ├── security/
│   │   └── crypto.py                # Encryption/decryption (Fernet)
│   ├── storage/                     # NEW (M4)
│   │   ├── __init__.py
│   │   └── filestore.py             # File storage abstraction (LocalFileStore)
│   ├── integrations/
│   │   └── qbo/
│   │       ├── oauth.py             # OAuth flow logic & token refresh (M3)
│   │       └── client.py            # QBO API client with PDF streaming (M3+M4)
│   ├── collections/
│   │   ├── scoring.py               # Priority scoring engine (M3)
│   │   └── service.py               # Sync, collections, and invoice detail (M3+M4)
│   └── api/
│       ├── health.py                # Health endpoints
│       ├── qbo_auth.py              # OAuth endpoints
│       ├── qbo_connection.py        # Connection management
│       ├── qbo_sync.py              # Sync endpoint (M3)
│       └── collections.py           # Collections + PDF endpoints (M3+M4)
├── alembic/
│   ├── env.py                       # Alembic environment
│   ├── script.py.mako               # Migration template
│   └── versions/
│       ├── 0001_initial.py          # Initial migration
│       ├── 0002_oauth_states.py     # OAuth states table
│       └── 0003_cache_tables.py     # Invoice & customer cache tables (M3)
├── tests/
│   ├── test_health.py               # Health endpoint tests
│   ├── test_crypto.py               # Encryption unit tests
│   ├── test_oauth.py                # OAuth unit tests
│   ├── test_integration_oauth.py    # OAuth integration tests (mocked)
│   ├── test_scoring.py              # Priority scoring tests (M3)
│   ├── test_sync_integration.py     # Sync integration tests with mocked QBO API (M3)
│   └── test_pdf_integration.py      # PDF download and caching tests (M4)
├── .env.example                     # Example environment variables
├── alembic.ini                      # Alembic configuration
├── docker-compose.yml               # Docker Compose configuration
├── Dockerfile                       # Docker image definition
├── pyproject.toml                   # Poetry dependencies
└── README.md                        # This file
```

## Running Database Migrations

### Create a new migration
```bash
poetry run alembic revision --autogenerate -m "description"
```

### Apply migrations
```bash
poetry run alembic upgrade head
```

### Rollback migrations
```bash
poetry run alembic downgrade -1
```

## Testing

Run all tests:
```bash
poetry run pytest
```

Run tests with coverage:
```bash
poetry run pytest --cov=app
```

## Security Notes

### Encryption
- Tokens are encrypted at rest using Fernet (symmetric encryption)
- `APP_ENCRYPTION_KEY` must be at least 32 characters
- Generate a secure key: `openssl rand -base64 32`
- **Key rotation is not yet implemented** - keep your encryption key secure and backed up

### OAuth State Protection
- CSRF protection via random state tokens
- State tokens expire after 10 minutes
- State tokens are single-use (marked as used after validation)
- Expired and used states are rejected

## Milestone Progress

### ✅ Milestone 1 (Complete)
- FastAPI skeleton
- Health and readiness endpoints
- Database models and migrations
- Docker setup
- Basic testing

### ✅ Milestone 2 (Complete)
- QuickBooks OAuth2 flow
- Token encryption at rest
- Connection management endpoints
- Comprehensive unit and integration tests
- CSRF protection with state tokens

### ✅ Milestone 3 (Complete)
- Invoice and customer synchronization from QBO
- Automatic token refresh with expiry handling
- Database cache tables for invoices and customers
- Deterministic priority scoring engine
- Collections dashboard API endpoints
- AR aggregates and filtering
- Comprehensive tests with mocked QBO API
- Priority bucket categorization (critical/high/medium/low)

### ✅ Milestone 4 (Complete)
- Invoice PDF download with streaming support
- Invoice detail endpoint with priority scoring
- QBO deeplink URL for invoices
- Optional PDF caching with configurable TTL
- LocalFileStore implementation (replaceable with S3)
- Automatic token refresh during PDF fetch
- Comprehensive tests with mocked QBO PDF endpoint
- Error handling for 404, 401, and 502 scenarios

### 🚧 Future Milestones
- Email notifications for collections
- Advanced reporting and analytics
- Multi-tenant UI
- Batch operations

## AR Copilot UI (Milestone A)

A professional 2-panel web interface for AR collections assistance has been built in the `/ui` folder.

### Features
- 2-panel layout: Left panel for artifacts, Right panel for chat
- Mock intent engine (no LLM required for Milestone A)
- Artifact replacement pattern: only one artifact shown at a time
- Chat context memory for follow-up commands
- Responsive design with Tailwind CSS

### Quick Start

```bash
cd ui
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

### Demo Script (Milestone A - Mock Engine)

1. Type: "What AR should I chase today?"
2. Type: "open invoice 1032"
3. Type: "Draft reminder email"
4. Type: "Show PDF"

See `ui/README.md` for complete documentation.

## AR Copilot Backend Chat API (Milestone B)

The backend now includes a real `/api/chat` endpoint with deterministic intent routing (no LLM) and session context memory.

### Features
- **POST /api/chat**: Process chat messages with intent detection
- **Deterministic intent router**: Keyword-based routing (no LLM required)
- **Session context memory**: Remembers last selected invoice/customer
- **Email template generator**: Tone-based email drafts (friendly/firm/final)
- **Tool calls**: List invoices, open invoice, draft email, show PDF
- **API key protection**: Optional X-API-Key header authentication
- **Comprehensive tests**: Unit tests for router + integration tests for API

### Quick Start (Milestone B Full Stack)

#### 1. Start Backend with Docker

```bash
# From project root
docker compose up --build -d

# Run migrations (includes new session_context table)
docker compose exec api alembic upgrade head
```

#### 2. Start UI

```bash
# From project root
cd ui
npm install
npm run dev
```

#### 3. Configure API Key (Optional)

If you set `API_KEY` in your `.env` file:

```bash
# In .env
API_KEY=your-secret-api-key-12345
```

Then in the UI:
1. Click "⚙️ Settings" button in the Chat panel header
2. Enter your API key
3. Click "Save"

The API key is stored in your browser's localStorage.

**Note:** If `API_KEY` is not set in `.env`, the backend runs in open mode (no auth required).

#### 4. Connect to QuickBooks (Optional but Recommended)

To get real invoice data:

```bash
# Open OAuth flow in browser
open http://localhost:8000/api/auth/qbo/start

# After connecting, sync invoices
curl -X POST http://localhost:8000/api/qbo/sync
```

If you don't connect to QuickBooks, the chat will return empty results.

### Demo Script (Milestone B - Real Backend)

Open UI at `http://localhost:3000` and try these commands:

#### Test 1: List Top AR to Chase
**Input:** "What AR should I chase today?"

**Expected:**
- Chat shows list of top invoices by priority
- No artifact change on left panel
- Session context updated with invoice list

#### Test 2: Open Specific Invoice
**Input:** "Open invoice INV1032"
(or use a real invoice ID from your QBO sandbox)

**Expected:**
- Left panel shows Invoice Card artifact
- Displays customer, balance, due date, days overdue, priority score
- Shows "Why chase this" bullets (score reasons)
- Session context updated with selected invoice

#### Test 3: Open by List Position
**Input:** "Open the second one"
(requires previous list command)

**Expected:**
- Opens the 2nd invoice from the last list
- Uses session context memory

#### Test 4: Draft Email with Context
**Input:** "Draft reminder email"

**Expected:**
- Left panel shows Email Draft artifact
- Uses the last selected invoice from context
- Tone based on days overdue (friendly/firm/final)
- Copy buttons for subject and body

#### Test 5: Show PDF
**Input:** "Show PDF"

**Expected:**
- Left panel shows PDF placeholder artifact
- URL points to `/api/collections/invoices/{id}/pdf`
- Uses last selected invoice from context

#### Test 6: Filter Overdue Invoices
**Input:** "Show invoices overdue more than 10 days"

**Expected:**
- Chat shows filtered list
- Only invoices with 10+ days overdue
- Threshold extracted from message

### Running Backend Tests

```bash
# Router unit tests
docker compose exec api poetry run pytest tests/test_copilot_router.py -v

# Chat API integration tests
docker compose exec api poetry run pytest tests/test_chat_api.py -v

# All tests
docker compose exec api poetry run pytest -v
```

### API Usage Example

**Request:**
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message": "What AR should I chase today?"
  }'
```

**Response:**
```json
{
  "assistant_message": "Here are the top 3 AR items to chase today (sorted by priority):",
  "chat_items": [
    {
      "type": "invoice",
      "id": "INV1032",
      "title": "Invoice 1032 - Acme Corporation",
      "subtitle": "$12,500.00 | 43 days overdue | Priority: 85",
      "metadata": {
        "invoice_id": "INV1032",
        "doc_number": "1032",
        "balance": 12500.0,
        "days_past_due": 43,
        "priority_score": 85
      }
    }
  ],
  "artifact": {
    "type": "none",
    "title": "",
    "payload": {}
  },
  "context": {
    "selected_invoice_id": null,
    "selected_customer_id": null,
    "last_invoice_list": ["INV1032", "INV1045", "INV1058"]
  }
}
```

### Supported Intents (Deterministic Routing)

| Intent | Trigger Keywords | Parameters | Example |
|--------|-----------------|------------|---------|
| TOP_AR_TO_CHASE | "chase", "top ar", "collect today", "priority" | None | "What AR should I chase today?" |
| OVERDUE_INVOICES | "overdue", "pending", "past due" | days_threshold | "Show invoices overdue more than 5 days" |
| OPEN_INVOICE | "open", "show invoice", "view invoice" | invoice_id OR list_position | "Open invoice 1032" OR "Open the first one" |
| DRAFT_EMAIL | "draft", "email", "reminder email" | invoice_id (optional, uses context) | "Draft reminder email" |
| SHOW_PDF | "pdf", "download pdf", "show pdf" | invoice_id (optional, uses context) | "Show PDF" |
| HELP | Fallback for unrecognized | None | "help" |

### Email Tone Selection

Tone is automatically selected based on days past due:

| Days Overdue | Tone | Template Style |
|--------------|------|---------------|
| 1-7 days | Friendly | Polite reminder with helpful tone |
| 8-30 days | Firm | Direct request with urgency |
| 30+ days | Final | Serious notice with consequences |

### Session Context Memory

Each chat session (identified by UUID) maintains:
- **last_selected_invoice_id**: For "draft email" and "show pdf" without specifying invoice
- **last_selected_customer_id**: Customer context
- **last_invoice_list**: For "open the first/second/third" commands
- **last_artifact_type**: Tracks last artifact shown

Context is stored in the database (`session_context` table) and persists across requests.

### Architecture (Milestone B)

```
UI (Next.js)
  ↓ POST /api/chat
Backend FastAPI
  ↓
app/api/chat.py (API endpoint)
  ↓
app/copilot/service.py (orchestration)
  ↓
├── app/copilot/router.py (intent detection)
├── app/copilot/templates.py (email generation)
├── app/db/crud.py (session context CRUD)
└── app/collections/service.py (invoice data access)
```

### Files Added in Milestone B

**Backend:**
- `alembic/versions/0005_session_context.py` - Session context table migration
- `app/db/models.py` - SessionContext model
- `app/copilot/router.py` - Deterministic intent router
- `app/copilot/templates.py` - Email template generator
- `app/copilot/service.py` - Chat orchestration service
- `app/api/chat.py` - POST /api/chat endpoint
- `tests/test_copilot_router.py` - Router unit tests
- `tests/test_chat_api.py` - Chat API integration tests

**UI:**
- `lib/chatApi.ts` - API client for /api/chat
- `components/ApiKeyModal.tsx` - API key settings modal
- Updated `app/page.tsx` - Calls real API instead of mock
- Updated `components/ChatPanel.tsx` - Loading states

### What's NOT Implemented Yet

- ❌ LLM integration (future milestone)
- ❌ Dynamic email generation with LLM (using templates for now)
- ❌ Multi-turn conversation memory (only last invoice/list remembered)
- ❌ Actual email sending (only drafts)

## AR Copilot with LLM Router + Composer (Milestone C)

The backend now supports optional LLM-based routing and composition with grounding, tenant-editable prompts, and comprehensive fallback mechanisms.

### Features

- **LLM Provider Interface**: Pluggable providers (OpenAI, Noop)
- **LLM Router**: Natural language intent detection with fallback to deterministic routing
- **LLM Composer**: Natural language response generation with grounding
- **FactPack Grounding**: Ensures LLM outputs only use verified facts (no hallucinations)
- **Validation Layer**: Strips invented invoice IDs, amounts, or other facts not in FactPack
- **Tenant Playbook**: Server-managed, editable prompts (system, router, composer, tone preferences)
- **Playbook API**: GET/PUT /api/playbook endpoints for customizing LLM behavior
- **Self-Hostable**: Bring your own OpenAI API key
- **Replaceable Providers**: Easy to swap OpenAI for other LLM providers
- **Comprehensive Tests**: All LLM calls mocked, no network required

### How to Enable LLM

#### 1. Configure Environment Variables

Add to your `.env` file:

```bash
# Enable LLM provider (set to "openai" or "none")
LLM_PROVIDER=openai

# Your OpenAI API key (get from https://platform.openai.com/api-keys)
OPENAI_API_KEY=sk-proj-...

# Optional: Model to use (default: gpt-4o-mini for cost efficiency)
OPENAI_MODEL=gpt-4o-mini

# Optional: Custom base URL for Azure OpenAI or proxies
OPENAI_BASE_URL=
```

#### 2. Restart Backend

```bash
docker compose up --build -d
```

#### 3. Test LLM-Enhanced Chat

The `/api/chat` endpoint will now use LLM for routing and composition:

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "550e8400-e29b-41d4-a716-446655440000",
    "message": "What AR should I chase today?"
  }'
```

### LLM Modes

| LLM_PROVIDER | Router | Composer | Description |
|--------------|--------|----------|-------------|
| `none` (default) | Deterministic keyword matching | Template-based | No LLM, no API costs, fast and predictable |
| `openai` | LLM with fallback to deterministic | LLM with FactPack grounding | Natural language understanding, dynamic responses |

### Grounding and Safety

The system enforces strict grounding to prevent LLM hallucinations:

**FactPack Builder**:
- Collects all verified facts from database and session context
- Includes: session context, tool results, business rules, today's date
- Passed to LLM composer as JSON

**Validation Layer**:
- Checks LLM output against FactPack
- Removes chat items with invalid invoice IDs
- Clears artifacts referencing non-existent data
- Replaces invalid output with safe error messages

**Example Grounding Check**:
```python
# LLM outputs invoice 9999 (not in FactPack)
# Validation catches it and returns:
{
  "artifact": {"type": "none"},
  "assistant_message": "I encountered an error retrieving that invoice. Please try again."
}
```

### Editing LLM Prompts (Playbook)

SMBs can customize LLM behavior without code changes via the Playbook API.

#### Get Current Playbook

```bash
curl http://localhost:8000/api/playbook \
  -H "X-API-Key: your-api-key"
```

**Response**:
```json
{
  "system_prompt": "You are a helpful AR collections copilot assistant.",
  "router_prompt": "You are a routing assistant for an AR collections copilot...",
  "composer_prompt": "You are a helpful assistant for an AR collections copilot...",
  "tone_prefs_json": "{\"friendly_max_days\": 7, \"firm_max_days\": 30, \"final_min_days\": 31}",
  "updated_at": "2026-02-27T12:00:00"
}
```

#### Update Playbook (Partial Update)

```bash
curl -X PUT http://localhost:8000/api/playbook \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-api-key" \
  -d '{
    "system_prompt": "You are a professional AR collections assistant for a dental practice.",
    "tone_prefs_json": "{\"friendly_max_days\": 5, \"firm_max_days\": 20, \"final_min_days\": 21}"
  }'
```

**Notes**:
- Accepts partial updates (only provided fields are changed)
- Validates prompt length (10-10,000 characters)
- Updates persist in database (`tenant_playbook` table)
- Changes take effect immediately on next `/api/chat` request

### Running Tests

All tests use mocked LLM responses (no network calls):

```bash
# Unit tests (router, composer, factpack, validation)
docker compose exec api poetry run pytest tests/test_llm_router.py -v
docker compose exec api poetry run pytest tests/test_llm_composer.py -v
docker compose exec api poetry run pytest tests/test_factpack.py -v

# Integration tests (chat API with mocked LLM)
docker compose exec api poetry run pytest tests/test_chat_api_llm.py -v

# Playbook API tests
docker compose exec api poetry run pytest tests/test_playbook_api.py -v

# All tests
docker compose exec api poetry run pytest -v
```

### Architecture (Milestone C)

```
UI (Next.js)
  ↓ POST /api/chat
Backend FastAPI
  ↓
app/api/chat.py
  ↓
app/copilot/service_llm.py (LLM orchestration)
  ↓
├── app/llm/provider.py (LLMProvider interface)
│   ├── openai_provider.py (OpenAI implementation)
│   └── noop.py (Deterministic fallback)
├── app/copilot/router_llm.py (LLM router with fallback)
├── app/copilot/factpack.py (Grounding data builder)
├── app/copilot/composer_llm.py (LLM composer)
├── app/copilot/validate.py (Output validation)
├── app/db/crud.py (playbook CRUD)
└── app/collections/service.py (tool calls)
```

### Files Added in Milestone C

**Backend:**
- `alembic/versions/0006_tenant_playbook.py` - Tenant playbook table migration
- `app/db/models.py` - TenantPlaybook model
- `app/llm/provider.py` - LLM provider interface
- `app/llm/noop.py` - No-op provider (deterministic)
- `app/llm/openai_provider.py` - OpenAI provider implementation
- `app/llm/schemas.py` - Pydantic schemas for router/composer outputs
- `app/copilot/router_llm.py` - LLM router with fallback
- `app/copilot/composer_llm.py` - LLM composer with grounding
- `app/copilot/factpack.py` - FactPack builder for grounding
- `app/copilot/validate.py` - Validation utilities
- `app/copilot/service_llm.py` - LLM-enhanced orchestration service
- `app/api/playbook.py` - GET/PUT /api/playbook endpoints
- `tests/test_llm_router.py` - LLM router unit tests
- `tests/test_llm_composer.py` - LLM composer and validation tests
- `tests/test_factpack.py` - FactPack builder tests
- `tests/test_chat_api_llm.py` - Chat API integration tests with mocked LLM
- `tests/test_playbook_api.py` - Playbook API tests

### Database Schema Update (Milestone C)

New table: **tenant_playbook**
- id (UUID, primary key)
- tenant_id (foreign key → tenants.id, unique)
- system_prompt (text)
- router_prompt (text)
- composer_prompt (text)
- tone_prefs_json (text, nullable)
- updated_at (datetime)
- created_at (datetime)

Run migration:
```bash
docker compose exec api alembic upgrade head
```

## AR Copilot Settings UI (Milestone D)

The UI now includes a comprehensive Settings modal with API key management and a playbook editor for customizing LLM behavior.

### Features

- **Settings Modal**: Professional 2-tab modal (Connection & Security + Copilot Instructions)
- **API Key Management**: Save/clear API key in browser localStorage with show/hide toggle
- **Playbook Editor**: Edit system prompt, router prompt, composer prompt, and tone preferences
- **JSON Validation**: Real-time validation for tone preferences JSON
- **Grounding Warning**: Alerts if composer prompt is missing grounding language
- **Toast Notifications**: Success/error feedback for all operations
- **Reset to Defaults**: Reset playbook to factory defaults with confirmation
- **Character Counters**: Live character count with max limits (10k per prompt)
- **Comprehensive Tests**: 39 passing tests (Vitest + React Testing Library)

### Quick Start

#### 1. Start Backend and UI

```bash
# Start backend
docker compose up --build -d
docker compose exec api alembic upgrade head

# Start UI
cd ui
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

#### 2. Configure API Key (if backend requires it)

1. Click **⚙️ Settings** button in the Chat panel header
2. Go to **Connection & Security** tab (active by default)
3. Enter your API key (if `API_KEY` is set in backend `.env`)
4. Click **Save**
5. API key is stored securely in browser localStorage
6. All API calls will include `X-API-Key` header automatically

**Note**: Leave API key blank if backend has no `API_KEY` configured (open mode).

#### 3. Customize Copilot Instructions (Optional)

1. Click **⚙️ Settings** button
2. Go to **Copilot Instructions** tab
3. Edit any of the following fields:
   - **System Prompt**: Overall LLM behavior and identity
   - **Router Prompt**: How LLM detects intents from user messages
   - **Composer Prompt**: How LLM generates responses with grounding
   - **Tone Preferences (JSON)**: Configure when to use friendly/firm/final tone
4. Click **Save Changes**
5. Changes take effect immediately on next chat message

**Default Tone Preferences**:
```json
{
  "friendly_max_days": 7,
  "firm_max_days": 30,
  "final_min_days": 31
}
```

**Grounding Warning**: The UI will warn you if your composer prompt is missing critical grounding language like "do not invent", "use only facts", or "factpack". This helps prevent LLM hallucinations.

#### 4. Reset to Factory Defaults

If your customizations cause unexpected behavior:

1. Go to **Copilot Instructions** tab
2. Click **Reset to Defaults**
3. Confirm the action
4. All prompts and tone preferences will be restored to factory defaults

### Settings Modal Features

#### Connection & Security Tab

- **API Key Input**: Password-masked input with show/hide toggle
- **Save Button**: Saves API key to localStorage (disabled when input is empty)
- **Clear Button**: Removes API key from localStorage (only visible when key exists)
- **Status Indicator**: Shows "✓ API key is configured" when key is saved
- **Security Notes**: Explains localStorage storage and security best practices

#### Copilot Instructions Tab

- **System Prompt**: 10-10,000 character textarea with live count
- **Router Prompt**: 10-10,000 character textarea with live count
- **Composer Prompt**: 10-10,000 character textarea with live count
- **Tone Preferences (JSON)**: Optional JSON object with validation
- **Last Updated**: Timestamp of last playbook modification
- **Save Changes**: Saves all changes to backend (disabled during save or when JSON is invalid)
- **Reset to Defaults**: Restores factory defaults with confirmation dialog
- **Loading Skeleton**: Shows while fetching playbook from backend
- **Grounding Warning**: Yellow alert if composer prompt lacks grounding language

### Running Frontend Tests

The UI includes comprehensive test coverage:

```bash
cd ui

# Run all tests (39 tests)
npm test

# Run tests in watch mode
npm run test

# Run tests once (CI mode)
npm run test:run
```

**Test Coverage**:
- ✅ Settings modal renders both tabs
- ✅ API key save/clear/visibility toggle
- ✅ API key persistence to localStorage
- ✅ Playbook load from backend API
- ✅ Playbook save with all fields
- ✅ JSON validation for tone preferences
- ✅ Grounding language detection
- ✅ Reset to defaults with confirmation
- ✅ Toast notifications for success/error
- ✅ Loading states (skeleton, "Saving...", "Resetting...")
- ✅ Tab navigation between Connection and Instructions
- ✅ Character count display
- ✅ Toast component auto-dismiss

### Backend API Endpoints

#### GET /api/playbook

Get current playbook configuration.

**Headers**:
- `X-API-Key` (optional): API key if backend requires it

**Response**:
```json
{
  "system_prompt": "You are a helpful AR collections copilot assistant.",
  "router_prompt": "You are a routing assistant...",
  "composer_prompt": "You are a helpful assistant...",
  "tone_prefs_json": "{\"friendly_max_days\": 7, \"firm_max_days\": 30, \"final_min_days\": 31}",
  "updated_at": "2026-02-28T12:00:00"
}
```

#### PUT /api/playbook

Update playbook configuration (partial update).

**Headers**:
- `X-API-Key` (optional): API key if backend requires it
- `Content-Type`: application/json

**Body**:
```json
{
  "system_prompt": "Updated system prompt",
  "router_prompt": "Updated router prompt",
  "composer_prompt": "Updated composer prompt",
  "tone_prefs_json": "{\"friendly_max_days\": 5}"
}
```

**Validation**:
- All prompts must be 10-10,000 characters
- `tone_prefs_json` must be valid JSON or null

**Response**: Same as GET /api/playbook

#### POST /api/playbook/reset

Reset playbook to factory defaults.

**Headers**:
- `X-API-Key` (optional): API key if backend requires it

**Response**: Same as GET /api/playbook (with default values)

**Behavior**:
- Deletes `tenant_playbook` row from database
- Returns default prompts and tone preferences
- Changes take effect immediately

### Files Added in Milestone D

**Frontend:**
- `vitest.config.ts` - Vitest configuration for testing
- `vitest.setup.ts` - Test setup with mocks (localStorage, matchMedia)
- `lib/storage.ts` - localStorage utility functions (getApiKey, setApiKey, etc.)
- `lib/apiClient.ts` - Fetch wrapper with automatic X-API-Key header injection
- `components/Toast.tsx` - Toast notification component (success/error/info)
- `components/SettingsModal.tsx` - Settings modal with tabs and playbook editor
- `components/__tests__/Toast.test.tsx` - Toast component tests (8 tests)
- `components/__tests__/SettingsModal.test.tsx` - Settings modal tests (31 tests)
- Updated `app/page.tsx` - Replaced ApiKeyModal with SettingsModal
- Updated `package.json` - Added test scripts and testing dependencies

**Backend:**
- `app/api/playbook.py` - Added POST /api/playbook/reset endpoint
- `tests/test_playbook_api.py` - Added tests for reset endpoint

**Testing Dependencies**:
- Vitest (test runner)
- @testing-library/react (React component testing)
- @testing-library/jest-dom (custom matchers)
- @vitejs/plugin-react (React support for Vitest)
- jsdom (browser environment simulation)

### Architecture (Milestone D)

```
UI Components
  ↓
SettingsModal
  ├── Connection & Security Tab
  │   └── API Key Input → localStorage (storage.ts)
  └── Copilot Instructions Tab
      └── Playbook Editor → Backend API (apiClient.ts)
          ↓
          GET /api/playbook
          PUT /api/playbook
          POST /api/playbook/reset
```

### What's NOT Implemented Yet

- ❌ Playbook versioning/history
- ❌ Multi-user playbook collaboration
- ❌ Import/export playbook as JSON file
- ❌ Playbook templates library
- ❌ Advanced prompt testing UI
- ❌ Multi-provider support (only OpenAI for now)
- ❌ Custom LLM fine-tuning
- ❌ Conversation history beyond current session context
- ❌ Actual email sending (still only drafts)

## Quickstart Demo (2 Minutes)

Want to see the full AR Copilot in action? Follow the **[DEMO_SCRIPT.md](DEMO_SCRIPT.md)** for a complete 2-minute walkthrough:

1. **Setup**: Configure `.env`, start backend + UI
2. **Connect**: OAuth to QuickBooks sandbox
3. **Sync**: Pull invoices and customers
4. **Chat**: Ask "What AR should I chase today?"
5. **Interact**: Open invoice → Draft email → Show PDF

See [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for step-by-step instructions.

## Troubleshooting

### OAuth Errors

#### "invalid_scope" Error

**Symptom**: OAuth redirect returns `invalid_scope` error

**Fix**:
1. Check your `.env` file has:
   ```bash
   INTUIT_SCOPES=com.intuit.quickbooks.accounting
   ```
2. If using multiple scopes, separate with spaces:
   ```bash
   INTUIT_SCOPES=com.intuit.quickbooks.accounting com.intuit.quickbooks.payment
   ```
3. Restart backend: `docker compose up --build -d`

#### "redirect_uri_mismatch" Error

**Symptom**: OAuth returns redirect URI mismatch

**Fix**:
1. In Intuit Developer Dashboard, set redirect URI to:
   ```
   http://localhost:8000/api/auth/qbo/callback
   ```
2. Update `.env`:
   ```bash
   INTUIT_REDIRECT_URL=http://localhost:8000/api/auth/qbo/callback
   ```
3. For ngrok/production, use your public URL
4. Restart backend

### API Key Errors

#### 401 Unauthorized on /api/* Endpoints

**Symptom**: UI shows "API key required" or "Invalid API key"

**Fix**:
1. Check backend `.env`:
   ```bash
   API_KEY=your-secret-key-12345
   ```
2. In UI, click **⚙️ Settings** → **Connection & Security**
3. Enter the same API key
4. Click **Save**
5. Click **Test Connection** to verify

**Note**: If `API_KEY` is not set in backend `.env`, leave UI API key blank (open mode)

### Sync Errors

#### "Sync already in progress" (409 Conflict)

**Symptom**: Sync button shows error "Sync already in progress"

**Cause**: Previous sync crashed without releasing lock, or concurrent syncs attempted

**Fix**:
```bash
# Force unlock sync lock
curl -X POST http://localhost:8000/api/admin/sync/unlock \
  -H "X-API-Key: your-api-key"

# Or in open mode (no API key):
curl -X POST http://localhost:8000/api/admin/sync/unlock
```

The sync lock has a 30-minute TTL and auto-expires, so waiting 30 minutes will also resolve this.

#### "Not connected to QuickBooks" (400)

**Symptom**: Sync fails with "No active QBO connection"

**Fix**:
1. Complete OAuth flow: `http://localhost:8000/api/auth/qbo/start`
2. Verify connection: `curl http://localhost:8000/api/qbo/connection`
3. Check status bar in UI shows "QBO: 🟢 Connected"

### No Data / Empty Results

#### Chat Returns Empty Lists

**Symptom**: "What AR should I chase?" returns empty list

**Causes & Fixes**:
1. **Invoices not synced yet**:
   - Click "Sync Now" button in status bar
   - Wait for "Sync complete!" message
   - Check status bar shows "Last Sync: Just now (X invoices)"

2. **QBO sandbox has no invoices with balance**:
   - Log into QuickBooks sandbox
   - Create test invoices with Balance > 0
   - Re-run sync

3. **Invoices are not overdue** (if filtering):
   - Try: "Show all invoices" instead of "overdue"
   - Check due dates in QuickBooks

### Database Issues

#### Local vs Docker DB Mismatch

**Symptom**: OAuth works in browser but not in Docker, or vice versa

**Cause**: Using different databases (local `app.db` vs Docker `/data/app.db`)

**Fix**:
- **For demo**: Use Docker exclusively
  ```bash
  docker compose up --build -d
  docker compose exec api alembic upgrade head
  ```
- **For local dev**: Use local setup exclusively
  ```bash
  poetry run alembic upgrade head
  poetry run uvicorn app.main:app --reload
  ```

#### Migrations Not Applied

**Symptom**: "Table X doesn't exist" errors

**Fix**:
```bash
# In Docker:
docker compose exec api alembic upgrade head

# Local:
poetry run alembic upgrade head
```

### LLM Errors

#### "LLM provider not configured" Warning

**Symptom**: Chat works but uses deterministic routing

**Expected**: This is normal when `LLM_PROVIDER` is not set or set to `none`

**To enable LLM**:
1. Add to `.env`:
   ```bash
   LLM_PROVIDER=openai
   OPENAI_API_KEY=sk-proj-...
   OPENAI_MODEL=gpt-4o-mini
   ```
2. Restart: `docker compose up --build -d`
3. Status bar will show "LLM: openai"

#### OpenAI API Errors

**Symptom**: Chat returns "OpenAI API error" messages

**Common Fixes**:
1. Check API key is valid: `echo $OPENAI_API_KEY`
2. Check billing/quota on OpenAI platform
3. Try cheaper model: `OPENAI_MODEL=gpt-4o-mini`
4. Fallback to deterministic mode: `LLM_PROVIDER=none`

### UI Errors

#### Build Fails

**Symptom**: `npm run build` fails with TypeScript errors

**Fix**:
```bash
cd ui
rm -rf .next node_modules package-lock.json
npm install
npm run build
```

#### API Calls Fail with CORS

**Symptom**: Browser console shows CORS errors

**Cause**: Backend not running or wrong URL

**Fix**:
1. Ensure backend is running: `docker compose ps`
2. Backend should be at `http://localhost:8000`
3. UI proxies `/api/*` to backend (configured in Next.js)

## Notes

- Database migrations must be run manually (not automatic on startup)
- Auto-creates default tenant on first OAuth flow
- Single-tenant mode (multi-tenant schema ready for future)
- Tokens stored encrypted in SQLite (PostgreSQL compatible)
- Backend is API only (UI is separate in `/ui` folder)
- Sandbox testing recommended before production use
- See **[DEMO_SCRIPT.md](DEMO_SCRIPT.md)** for complete demo walkthrough
