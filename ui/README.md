# AR Collections Copilot - UI (Milestone A)

A professional 2-panel web interface for AI-powered accounts receivable collections assistance.

## Features

- **2-Panel Layout**: Left panel for artifact output, right panel for chat
- **Artifact Replacement**: Only one artifact shown at a time (invoice card, email draft, or PDF placeholder)
- **Chat Context Memory**: Remembers last selected invoice for follow-up commands
- **Mock Intent Engine**: Keyword-based command routing (no LLM required)
- **Responsive Design**: Mobile-friendly with vertical stacking

## Setup

```bash
# Install dependencies
npm install

# Run development server
npm run dev
```

The app will be available at `http://localhost:3000`

## Milestone A Demo Script

Follow these steps to see the full UX flow:

### Step 1: View Top AR Items
**Type or click**: "Top AR to chase today"

**Expected**: Chat shows a list of 3 invoices with balances and priority scores. No artifact change on the left.

### Step 2: Open Invoice Details
**Type or click**: "open invoice 1032"

**Expected**:
- Left panel displays Invoice Card artifact with full details (customer, balance, due date, days overdue, priority score, "Why" bullets)
- Chat confirms the invoice is displayed
- "Draft Email" and "Download PDF" buttons available

### Step 3: Draft Reminder Email
**Type or click**: "Draft reminder email"

**Expected**:
- Left panel switches to Email Draft artifact
- Shows subject line and email body for Invoice 1032 (uses context memory)
- Copy buttons available for subject and body

### Step 4: View PDF
**Type or click**: "Show PDF"

**Expected**:
- Left panel switches to PDF Placeholder artifact
- Shows mock PDF viewer with filename
- "Open in new tab" and "Download" buttons available

## Architecture

### Components

- **`app/page.tsx`**: Main layout with 2-panel structure
- **`components/ChatPanel.tsx`**: Chat interface with messages, quick prompts, and input
- **`components/ArtifactPanel.tsx`**: Artifact renderer that switches based on type
- **`components/artifacts/InvoiceCard.tsx`**: Invoice detail card
- **`components/artifacts/EmailDraft.tsx`**: Email draft with copy buttons
- **`components/artifacts/PdfPlaceholder.tsx`**: PDF viewer placeholder

### Logic

- **`lib/mockEngine.ts`**: Mock intent engine with keyword matching
  - Detects intents: list, open invoice, draft email, show PDF
  - Maintains `lastSelectedInvoiceId` for context
  - Returns updated chat state and artifact

### Types

- **`types.ts`**: TypeScript interfaces for messages, artifacts, and state

## Mock Behavior

### Supported Commands

1. **List invoices**: "top AR", "chase today", "overdue"
   - Returns chat list only (no artifact change)

2. **Open invoice**: "open invoice 1032", "show invoice 1045"
   - Sets artifact to invoice card
   - Updates `lastSelectedInvoiceId`

3. **Draft email**: "draft email", "draft reminder email"
   - Uses `lastSelectedInvoiceId` if no invoice specified
   - Sets artifact to email draft

4. **Show PDF**: "show pdf", "pdf"
   - Uses `lastSelectedInvoiceId` if no invoice specified
   - Sets artifact to PDF placeholder

### Mock Data

Three invoices available:
- **1032**: Acme Corporation - $12,500 (43 days overdue, priority 85)
- **1045**: Widget Inc - $8,200 (26 days overdue, priority 72)
- **1058**: Beta Solutions - $5,400 (17 days overdue, priority 68)

## What's NOT Implemented (Future Milestones)

- No LLM integration
- No QuickBooks API calls
- No real PDF rendering
- No authentication
- No backend persistence
- No actual email sending

## Tech Stack

- **Next.js 15** (App Router)
- **React 18**
- **TypeScript**
- **Tailwind CSS**
- Client-side only (no API routes needed for Milestone A)

## File Structure

```
ui/
├── app/
│   ├── layout.tsx          # Root layout
│   ├── page.tsx            # Main 2-panel page
│   └── globals.css         # Tailwind imports
├── components/
│   ├── ChatPanel.tsx       # Right panel: chat
│   ├── ArtifactPanel.tsx   # Left panel: artifact renderer
│   └── artifacts/
│       ├── InvoiceCard.tsx
│       ├── EmailDraft.tsx
│       └── PdfPlaceholder.tsx
├── lib/
│   └── mockEngine.ts       # Intent detection & state updates
├── types.ts                # TypeScript types
├── package.json
├── tailwind.config.ts
├── tsconfig.json
└── README.md               # This file
```

## Notes

- All artifact transitions replace the previous artifact (MVP rule: one at a time)
- Small answers like invoice lists stay in chat only
- Quick prompt buttons provide easy access to common commands
- Clean, professional styling with Tailwind
- Fully responsive layout
