# Quick Start Guide - Milestone B

## Run Milestone B Full Stack (Backend + UI)

### Step 1: Start Backend

```bash
cd qbo-collections-copilot

# Start backend with Docker
docker compose up --build -d

# Run migrations (includes session_context table)
docker compose exec api alembic upgrade head

# Verify backend is running
curl http://localhost:8000/health
```

Expected: `{"status":"ok","service":"qbo-collections-copilot","version":"0.1.0"}`

### Step 2: Start UI

```bash
# From project root
cd ui

# Install dependencies (first time only)
npm install

# Start development server
npm run dev
```

Expected: UI runs at `http://localhost:3000`

### Step 3: Open UI and Test

Open browser to: `http://localhost:3000`

Try these commands in order:

1. **"What AR should I chase today?"**
   - Should return: "I can help you with AR collections! Try asking..."
   - Reason: No invoices in database yet

2. **Connect to QuickBooks and sync** (optional but recommended):
   ```bash
   # Open OAuth flow in new browser tab
   open http://localhost:8000/api/auth/qbo/start

   # After connecting, sync invoices
   curl -X POST http://localhost:8000/api/qbo/sync
   ```

3. **Retry**: "What AR should I chase today?"
   - Should return: List of invoices with priority scores
   - Chat shows invoice items
   - Left panel stays empty (no artifact)

4. **"Open invoice [ID]"** (use an ID from the list)
   - Left panel shows Invoice Card
   - Displays customer, balance, due date, priority
   - Shows "Why chase this" bullets

5. **"Draft reminder email"**
   - Left panel shows Email Draft
   - Uses the invoice from step 4 (context memory)
   - Tone based on days overdue
   - Copy buttons work

6. **"Show PDF"**
   - Left panel shows PDF placeholder
   - Uses the invoice from step 4 (context memory)

## Optional: Configure API Key

If you want to enable API key protection:

### Step 1: Set API Key in Backend

```bash
# Edit .env file
cd qbo-collections-copilot
echo "API_KEY=my-secret-key-12345" >> .env

# Restart backend
docker compose restart api
```

### Step 2: Configure in UI

1. Click "⚙️ Settings" button in Chat panel header
2. Enter: `my-secret-key-12345`
3. Click "Save"

Now all `/api/chat` requests will include the API key.

## Test Commands Summary

| Command | Expected Behavior |
|---------|------------------|
| "What AR should I chase today?" | List invoices in chat |
| "Show invoices overdue more than 10 days" | Filtered list |
| "Open invoice INV1032" | Show invoice card on left |
| "Open the first one" | Show first invoice from last list |
| "Draft reminder email" | Show email draft on left |
| "Show PDF" | Show PDF placeholder on left |
| "help" | Show help message |

## Run Tests

### Backend Tests (requires Docker backend running)

```bash
# Router unit tests
docker compose exec api poetry run pytest tests/test_copilot_router.py -v

# Chat API integration tests
docker compose exec api poetry run pytest tests/test_chat_api.py -v

# All tests
docker compose exec api poetry run pytest -v
```

### UI Build Test

```bash
cd ui
npm run build
```

Expected: `✓ Compiled successfully`

## Troubleshooting

### Issue: "Session ID must be a valid UUID"

**Cause**: UI not generating valid session ID

**Fix**: Clear browser localStorage and refresh:
```javascript
// In browser console:
localStorage.clear()
location.reload()
```

### Issue: "API key required"

**Cause**: Backend has `API_KEY` set but UI doesn't have it configured

**Fix**:
1. Click "⚙️ Settings" in UI
2. Enter the API key from your `.env` file
3. Click "Save"

### Issue: Empty invoice lists

**Cause**: No invoices synced from QuickBooks

**Fix**:
```bash
# Connect to QuickBooks
open http://localhost:8000/api/auth/qbo/start

# Sync invoices
curl -X POST http://localhost:8000/api/qbo/sync
```

### Issue: "Invoice not found"

**Cause**: Using wrong invoice ID

**Fix**: First list invoices, then use an ID from the results:
```bash
curl http://localhost:8000/api/collections/invoices
```

## Architecture Flow

```
User types in Chat Panel (UI)
         ↓
   POST /api/chat
         ↓
app/api/chat.py (validates request)
         ↓
app/copilot/service.py (orchestrates)
         ↓
    ┌────┴────┐
    ↓         ↓
router.py  context CRUD
    ↓         ↓
intent → tool call → DB query
    ↓
Response with artifact + context
         ↓
UI updates left panel + chat
```

## Files You Can Edit to Test

### Add New Intent

Edit: `app/copilot/router.py`
```python
def route_intent(message: str) -> ParsedIntent:
    # Add your keyword check
    if "my keyword" in lower_msg:
        return ParsedIntent(intent=Intent.MY_INTENT)
```

### Add New Email Template

Edit: `app/copilot/templates.py`
```python
def get_email_tone(days_past_due: int) -> EmailTone:
    # Modify tone thresholds
    if days_past_due <= 3:  # changed from 7
        return EmailTone.FRIENDLY
```

### Customize Quick Prompts

Edit: `ui/components/ChatPanel.tsx`
```typescript
const quickPrompts = [
  "Your custom prompt 1",
  "Your custom prompt 2",
  // ...
];
```

## Next Steps

- ✅ Milestone B is complete
- 🚧 Next: Milestone C (LLM integration)
  - Replace keyword router with LLM-based intent detection
  - Generate dynamic email content with LLM
  - Add conversational context memory

## Documentation

- **Full README**: `/README.md` (comprehensive)
- **Milestone B Summary**: `/MILESTONE_B_SUMMARY.md` (detailed)
- **UI README**: `/ui/README.md` (UI-specific)
- **UI Milestone A Summary**: `/ui/MILESTONE_A_SUMMARY.md` (UI skeleton)

---

Questions? Check the main README or run:
```bash
curl http://localhost:8000/health
```
