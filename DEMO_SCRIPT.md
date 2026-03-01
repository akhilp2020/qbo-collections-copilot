# AR Copilot - 2-Minute Demo Script

**Version**: Milestones A-D integrated (Showcase-ready)

## Prerequisites

- Docker and Docker Compose installed
- QuickBooks Sandbox account with test invoices
- Intuit Developer App credentials (Client ID, Client Secret)

## Setup (One-time, ~2 minutes)

### 1. Configure Environment

```bash
cd qbo-collections-copilot
cp .env.example .env
```

Edit `.env`:
```bash
# Required
APP_ENCRYPTION_KEY=your-very-secure-encryption-key-at-least-32-characters-long
INTUIT_CLIENT_ID=your-client-id-from-intuit
INTUIT_CLIENT_SECRET=your-client-secret-from-intuit
INTUIT_REDIRECT_URL=http://localhost:8000/api/auth/qbo/callback
INTUIT_ENV=sandbox

# Optional - for API key protection (leave blank for open demo mode)
API_KEY=demo-secret-key-12345

# Optional - for LLM features (leave blank to use deterministic routing)
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-...
```

**Tip**: Generate encryption key with `openssl rand -base64 32`

### 2. Start Backend

```bash
# Build and start
docker compose up --build -d

# Run migrations
docker compose exec api alembic upgrade head

# Check health
curl http://localhost:8000/health
```

### 3. Start UI

```bash
cd ui
npm install
npm run dev
```

Open browser: `http://localhost:3000`

---

## Demo Flow (~2 minutes)

### Step 1: Configure API Key (if API_KEY is set in backend)

**Time**: 10 seconds

1. Click **⚙️ Settings** button (top right of chat panel)
2. On **Connection & Security** tab:
   - Enter your API key: `demo-secret-key-12345`
   - Click **Save**
   - ✅ Should see "API key saved successfully"
3. Click **Test Connection** button
   - ✅ Should see "Connection successful! API key is valid."
4. Leave modal open and switch to **Copilot Instructions** tab (optional peek)
   - Shows system prompt, router prompt, composer prompt
   - Can edit and save changes
   - **Note**: Don't edit now, just observe
5. Click **Close**

**Expected State**:
- Green "✓ API key is configured" indicator
- Status bar shows: QBO: Disconnected | Last Sync: Never

---

### Step 2: Connect to QuickBooks

**Time**: 20 seconds

1. Open new browser tab: `http://localhost:8000/api/auth/qbo/start`
2. You'll be redirected to Intuit OAuth page
3. Log in with your Intuit sandbox account
4. Select a sandbox company
5. Click **Authorize**
6. You'll be redirected back with success message:
   ```json
   {"status": "connected", "realm_id": "...", "expires_at": "..."}
   ```
7. Return to UI (`http://localhost:3000`)

**Expected State**:
- Status bar now shows: **QBO: 🟢 Connected**

---

### Step 3: Sync Invoices

**Time**: 10 seconds

1. Click **Sync Now** button in status bar
2. Wait for sync to complete (~5-10 seconds)
3. ✅ Chat shows: "Sync complete! Synced X invoices and Y customers."

**Expected State**:
- Status bar shows: Last Sync: Just now (X invoices)

---

### Step 4: Chat Demo - Top AR to Chase

**Time**: 15 seconds

1. In chat input, type:
   ```
   What AR should I chase today?
   ```
2. Press Enter
3. ✅ **Expected**:
   - Chat shows list of top 3 invoices by priority
   - Each item shows: Invoice #, Customer, Amount, Days overdue, Priority score
   - **No artifact on left** (list view doesn't change artifact)

---

### Step 5: Open Specific Invoice

**Time**: 15 seconds

1. Note an invoice ID from the list (e.g., "INV-1032")
2. Type in chat:
   ```
   Open invoice 1032
   ```
   (Or: "Open the first one" to use list context)
3. Press Enter
4. ✅ **Expected**:
   - **Left panel** shows **Invoice Card** artifact with:
     - Invoice number and priority badge
     - Customer name, balance, due date, days overdue
     - "Why chase this?" bullets (score reasons)
     - **Action buttons**: "Show PDF" and "Draft Email"
   - Chat confirms: "Here's invoice 1032..."

---

### Step 6: Draft Reminder Email

**Time**: 15 seconds

1. Click **Draft Email** button on the invoice card

   (Or type in chat: `draft reminder email`)
2. ✅ **Expected**:
   - **Left panel** switches to **Email Draft** artifact
   - Shows:
     - Subject line
     - Email body with tone (friendly/firm/final based on days overdue)
     - **Copy buttons** for subject and body
   - Chat confirms: "Here's a reminder email for invoice 1032..."

**Try**: Click "Copy Subject" or "Copy Body" buttons to test

---

### Step 7: Show PDF

**Time**: 10 seconds

1. Click **Show PDF** button on the email draft (if present)

   (Or type in chat: `show pdf`)
2. ✅ **Expected**:
   - **Left panel** switches to **PDF Viewer** artifact
   - Shows PDF download link for the invoice
   - Link points to: `/api/collections/invoices/{id}/pdf`
   - Click link to download actual PDF from QuickBooks

---

### Step 8: Filter Overdue Invoices (Advanced)

**Time**: 15 seconds

1. Type in chat:
   ```
   Show invoices overdue more than 10 days
   ```
2. ✅ **Expected**:
   - Chat shows filtered list
   - Only invoices with 10+ days overdue
   - Each item includes priority score and context

---

## Demo Success Criteria

✅ All of the following should work:

1. **OAuth flow**: Connects to QBO sandbox without errors
2. **Sync**: Completes successfully, shows invoice count
3. **Status bar**: Shows QBO connection, last sync time, LLM provider
4. **Chat routing**: Correctly detects intents (list, open, draft, show pdf)
5. **Artifacts**: Replace correctly on left panel (invoice → email → pdf)
6. **Action buttons**: "Show PDF" and "Draft Email" trigger chat commands
7. **No data**: Helpful suggestions when no invoices synced
8. **Settings**: API key save/test/clear works, playbook editor loads

---

## Troubleshooting

### OAuth Error: "invalid_scope"
**Fix**: Check `.env` has `INTUIT_SCOPES=com.intuit.quickbooks.accounting` (space-separated if multiple)

### API Key Error: 401 Unauthorized
**Fix**:
1. Check backend `.env` has `API_KEY=demo-secret-key-12345`
2. In UI Settings, enter the same API key
3. Test connection with "Test Connection" button

### Sync Lock Stuck: "Sync already in progress"
**Fix**: Force unlock:
```bash
curl -X POST http://localhost:8000/api/admin/sync/unlock \
  -H "X-API-Key: demo-secret-key-12345"
```

### No Invoices Returned
**Check**:
1. QBO sandbox company has invoices with Balance > 0
2. Sync completed successfully (check status bar)
3. Try: "Show all invoices" or "What AR should I chase?"

### Local vs Docker DB Mismatch
**Symptom**: OAuth works in browser but not in Docker
**Fix**: Use Docker for demo (don't mix local dev and Docker)

---

## Advanced: LLM Mode

If you set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`:

1. Restart backend: `docker compose up --build -d`
2. Status bar shows: **LLM: openai**
3. Chat uses natural language understanding (not just keywords)
4. Try: "I need to contact Acme Corp about their overdue payment"
   - LLM router detects intent and extracts customer name
5. Responses are more natural and context-aware

**Default**: `LLM_PROVIDER=none` (deterministic routing, no API costs)

---

## Clean Up

```bash
# Stop all services
docker compose down

# Stop UI
cd ui
# Press Ctrl+C
```

---

## Demo Script Summary

| Step | Action | Time | Success Indicator |
|------|--------|------|-------------------|
| 1 | Configure API Key | 10s | ✅ Green check in Settings |
| 2 | Connect QBO | 20s | 🟢 Connected in status bar |
| 3 | Sync Invoices | 10s | Chat shows "Sync complete!" |
| 4 | List Top AR | 15s | Chat shows top 3 invoices |
| 5 | Open Invoice | 15s | Left panel shows invoice card |
| 6 | Draft Email | 15s | Left panel shows email draft |
| 7 | Show PDF | 10s | Left panel shows PDF viewer |
| 8 | Filter (Advanced) | 15s | Chat shows filtered list |
| **Total** | | **~2 min** | |

---

## Key Features Demonstrated

- ✅ QuickBooks OAuth integration
- ✅ Invoice synchronization
- ✅ Priority scoring (critical/high/medium/low)
- ✅ Artifact replacement pattern (invoice → email → pdf)
- ✅ Chat context memory (remembers last invoice/list)
- ✅ Action buttons on artifacts (Draft Email, Show PDF)
- ✅ Status indicators (QBO connection, sync status)
- ✅ API key protection
- ✅ Settings modal (API key + playbook editor)
- ✅ Real PDF download from QuickBooks
- ✅ Tone-based email templates (friendly/firm/final)
- ✅ No-data experience with helpful suggestions

---

## Next Steps

After demo:
1. Edit playbook in Settings → Copilot Instructions
2. Try different email tones by adjusting `tone_prefs_json`
3. Enable LLM for natural language routing
4. Test with your own QuickBooks production data (change `INTUIT_ENV=production`)

---

**End of Demo Script** 🎉
