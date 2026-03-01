# Milestone 5 Additions - README Sections

## Append to README.md

### Security (Milestone 5)

#### Data Privacy
- **All data stays local**: Invoice, customer, and token data stored in your database
- **Encrypted at rest**: OAuth tokens encrypted using Fernet (AES-based symmetric encryption)
- **No external transmission**: Data only sent to QuickBooks API (your account)
- **Self-hostable**: Full control over your deployment and data

#### Encryption Key
- **Required**: `APP_ENCRYPTION_KEY` must be at least 32 characters
- **Validated on startup**: Application fails fast if key is missing or too short
- **Generate secure key**:
  ```bash
  openssl rand -base64 32
  ```
- **⚠️ Key Rotation**: Not yet implemented. Keep your key secure and backed up. Rotating the key will require re-authorizing QuickBooks.

#### API Key Protection (Optional)
- **Optional security layer** for self-hosted deployments
- Set `API_KEY` environment variable to enable protection
- When enabled:
  - Most `/api/*` endpoints require `X-API-Key` header
  - Health (`/health`, `/ready`) and metrics (`/metrics`) remain open
  - **OAuth routes exempt**: `/api/auth/qbo/start` and `/api/auth/qbo/callback` do not require API key
    - **Why**: Browser redirects cannot include custom headers
    - **Security**: OAuth flow uses state parameter and server-side validation
  - All business endpoints (sync, collections, PDF download) require API key
  - Returns 401 if missing or invalid
- When not set:
  - All endpoints remain open (easier for local development)

Example with API key:
```bash
# Protected endpoint - requires API key
curl -H "X-API-Key: your-secret-key" http://localhost:8000/api/qbo/connection

# OAuth start - no API key needed (browser redirect)
curl http://localhost:8000/api/auth/qbo/start
```

---

### Configuration Reference (All Environment Variables)

#### Application Settings
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `APP_NAME` | No | `qbo-collections-copilot` | Application name |
| `APP_VERSION` | No | `0.1.0` | Application version |
| `APP_ENV` | No | `dev` | Environment (dev/staging/production) |
| `LOG_LEVEL` | No | `INFO` | Logging level (DEBUG/INFO/WARNING/ERROR) |
| `DB_URL` | No | `sqlite:////data/app.db` | Database connection URL |
| `SESSION_SECRET` | No | `change-me` | Session secret ⚠️ Change in production! |
| `APP_BASE_URL` | No | `http://localhost:8000` | Base URL for callbacks |

#### Security Settings
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `APP_ENCRYPTION_KEY` | **YES** | - | Encryption key for tokens (32+ characters) |
| `API_KEY` | No | `` (empty) | API key for endpoint protection (optional) |

#### QuickBooks OAuth
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `INTUIT_CLIENT_ID` | **YES** | - | Your Intuit app Client ID |
| `INTUIT_CLIENT_SECRET` | **YES** | - | Your Intuit app Client Secret |
| `INTUIT_REDIRECT_URL` | No | `http://localhost:8000/api/auth/qbo/callback` | OAuth callback URL |
| `INTUIT_ENV` | No | `sandbox` | Intuit environment (`sandbox` or `production`) |
| `INTUIT_SCOPES` | No | `com.intuit.quickbooks.accounting` | OAuth scopes (do not change) |

#### Tenant
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `TENANT_NAME` | No | `Default Tenant` | Default tenant name |

#### PDF Caching (Milestone 4)
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PDF_CACHE_TTL_MINUTES` | No | `0` | PDF cache TTL in minutes (0 = no caching) |

#### Reliability Settings (Milestone 5)
| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `QBO_CONNECT_TIMEOUT` | No | `5` | Connection timeout to QBO API (seconds) |
| `QBO_READ_TIMEOUT` | No | `30` | Read timeout from QBO API (seconds) |
| `QBO_MAX_RETRIES` | No | `3` | Maximum retry attempts for failed requests |
| `QBO_CIRCUIT_BREAKER_THRESHOLD` | No | `5` | Failures before circuit breaker opens |
| `QBO_CIRCUIT_BREAKER_TIMEOUT` | No | `60` | Seconds to wait before retrying when circuit is open |

---

### Common Issues and Troubleshooting

#### Issue: "APP_ENCRYPTION_KEY is required but not set"
**Cause**: Missing or empty `APP_ENCRYPTION_KEY` in `.env` file.

**Solution**:
1. Generate a secure key:
   ```bash
   openssl rand -base64 32
   ```
2. Add to `.env`:
   ```bash
   APP_ENCRYPTION_KEY=<your-generated-key>
   ```
3. Restart application

---

#### Issue: "APP_ENCRYPTION_KEY must be at least 32 characters"
**Cause**: Encryption key is too short.

**Solution**: Generate a new 32+ character key (see above).

---

#### Issue: "Redirect URL mismatch" during OAuth
**Cause**: Redirect URL in Intuit dashboard doesn't match `INTUIT_REDIRECT_URL`.

**Solution**:
1. Check your `.env`:
   ```bash
   INTUIT_REDIRECT_URL=http://localhost:8000/api/auth/qbo/callback
   ```
2. Go to Intuit Developer Dashboard → Your App → Keys & OAuth
3. Ensure Redirect URI matches exactly
4. For ngrok: Update both `.env` and Intuit dashboard with ngrok URL

---

#### Issue: `/ready` endpoint returns "not_ready"
**Cause**: Database connection failed or database file doesn't exist.

**Solution**:
1. Check `DB_URL` in `.env`
2. Ensure `/data` directory exists:
   ```bash
   mkdir -p /data
   ```
3. Run migrations:
   ```bash
   poetry run alembic upgrade head
   # Or in Docker:
   docker compose exec api alembic upgrade head
   ```

---

#### Issue: "Sync already in progress"
**Cause**: Another sync is running, or previous sync didn't release lock.

**Solution**:
1. Wait for current sync to complete
2. If stuck, check logs for errors
3. Stale locks auto-expire after 30 minutes
4. Or manually clear stale locks (advanced):
   ```sql
   DELETE FROM sync_locks WHERE expires_at < datetime('now');
   ```

---

#### Issue: "QuickBooks service temporarily unavailable" (503)
**Cause**: Circuit breaker is open due to repeated QBO API failures.

**Solution**:
1. Check QuickBooks status: https://status.developer.intuit.com
2. Check your internet connection
3. Check logs for underlying error
4. Circuit breaker auto-resets after 60 seconds
5. Verify OAuth tokens are still valid

---

#### Issue: Switching from Sandbox to Production
**Cause**: Need to change QBO environment.

**Solution**:
1. Update `.env`:
   ```bash
   INTUIT_ENV=production
   ```
2. Disconnect from sandbox:
   ```bash
   curl -X POST http://localhost:8000/api/qbo/disconnect
   ```
3. Restart application
4. Re-authorize with production QuickBooks company
5. **⚠️ Important**: Ensure Intuit app is approved for production use

---

#### Issue: Encryption Key Rotation
**Cause**: Need to change encryption key for security.

**Current Limitation**: Key rotation not yet implemented.

**Workaround**:
1. Disconnect from QuickBooks:
   ```bash
   curl -X POST http://localhost:8000/api/qbo/disconnect
   ```
2. Update `APP_ENCRYPTION_KEY` in `.env`
3. Delete old encrypted tokens from database:
   ```sql
   DELETE FROM qbo_connections;
   ```
4. Restart application
5. Re-authorize with QuickBooks
6. Re-sync data

**Future**: Automatic key rotation with re-encryption support.

---

### Developer Commands (Makefile)

Quick reference for development tasks:

```bash
# Development
make dev         # Run local dev server with auto-reload
make test        # Run all tests
make test-cov    # Run tests with coverage report
make migrate     # Run database migrations

# Docker
make docker-up   # Build and start Docker containers
make docker-down # Stop Docker containers

# Code Quality
make lint        # Run linting checks (ruff)
make format      # Auto-format code (ruff)
make clean       # Remove temporary files

# Help
make help        # Show all available commands
```

---

### Metrics Endpoint (Milestone 5)

#### GET /metrics

Lightweight monitoring endpoint for observability.

**Response:**
```json
{
  "sync": {
    "total_runs": 42,
    "last_status": "success",
    "last_run_at": "2026-02-26T12:00:00",
    "last_invoices_count": 150,
    "last_customers_count": 45
  },
  "qbo_api": {
    "circuit_breaker": {
      "is_open": false,
      "failure_count": 0,
      "last_failure": null
    },
    "errors_count": 2
  },
  "pdf": {
    "downloads_count": 78,
    "cache_hits": 12,
    "cache_misses": 66
  }
}
```

**Access:**
- No authentication required (even with `API_KEY` enabled)
- Useful for monitoring and health checks
- No sensitive data exposed

---

### Milestone Progress (Update)

#### ✅ Milestone 5 (Complete - CURRENT)
- Security hardening (encryption validation, API key protection)
- Reliability improvements (retries, circuit breaker, sync locking)
- Observability (request ID tracing, metrics endpoint)
- Developer experience (Makefile, comprehensive tests)
- CI/CD workflow (GitHub Actions with linting and tests)
- Configuration validation with fail-fast startup
- Structured logging with correlation IDs
- Production-ready quality and tooling

---

### Notes (Update)

- Database migrations must be run manually (not automatic on startup)
- Auto-creates default tenant on first OAuth flow
- Single-tenant mode (multi-tenant schema ready for future)
- Tokens stored encrypted in SQLite (PostgreSQL compatible)
- Circuit breaker and sync locks are in-memory/database (not distributed)
- Metrics are in-memory (lost on restart, suitable for single-instance deployments)
- No UI components (API only)
- Sandbox testing recommended before production use
- Self-hostable with full control over data and deployment
