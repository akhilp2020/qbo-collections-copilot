"""Copilot service layer - orchestrates intent routing, context, and tool calls."""
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.collections.service import get_invoice_detail, get_invoices_with_scoring
from app.copilot.router import Intent, ParsedIntent, route_intent
from app.copilot.templates import generate_email_draft
from app.db.crud import get_or_create_session_context, update_session_context


@dataclass
class ChatItem:
    """Structured chat item for list rendering."""

    type: str  # "invoice", "customer", etc.
    id: str
    title: str
    subtitle: str
    metadata: dict[str, Any]


@dataclass
class ArtifactPayload:
    """Artifact payload data."""

    type: str  # "invoice", "email", "pdf", "none"
    title: str
    payload: dict[str, Any]
    url: Optional[str] = None


@dataclass
class ContextMemory:
    """Session context memory."""

    selected_invoice_id: Optional[str]
    selected_customer_id: Optional[str]
    last_invoice_list: list[str]


@dataclass
class ChatResponse:
    """Complete chat response."""

    assistant_message: str
    chat_items: list[ChatItem]
    artifact: ArtifactPayload
    context: ContextMemory
    meta: dict[str, Any] | None = None


def process_chat_message(
    db: Session,
    session_id: str,
    tenant_id: str,
    user_message: str,
) -> ChatResponse:
    """Process user chat message and generate response.

    Main orchestration function that:
    1. Retrieves/creates session context
    2. Routes message to intent
    3. Executes appropriate tool call
    4. Updates session context
    5. Returns structured response

    Args:
        db: Database session
        session_id: Chat session UUID
        tenant_id: Tenant ID
        user_message: User's message text

    Returns:
        ChatResponse with message, items, artifact, and updated context
    """
    # Get or create session context
    session_ctx = get_or_create_session_context(db, session_id, tenant_id)

    # Parse last invoice list from JSON
    last_invoice_list = []
    if session_ctx.last_invoice_list_json:
        try:
            last_invoice_list = json.loads(session_ctx.last_invoice_list_json)
        except json.JSONDecodeError:
            pass

    # Route intent
    parsed = route_intent(user_message)

    # Process based on intent
    if parsed.intent == Intent.TOP_AR_TO_CHASE:
        return handle_top_ar_to_chase(db, session_id, tenant_id, session_ctx, last_invoice_list)

    elif parsed.intent == Intent.OVERDUE_INVOICES:
        return handle_overdue_invoices(db, session_id, tenant_id, session_ctx, parsed, last_invoice_list)

    elif parsed.intent == Intent.OPEN_INVOICE:
        return handle_open_invoice(db, session_id, tenant_id, session_ctx, parsed, last_invoice_list)

    elif parsed.intent == Intent.DRAFT_EMAIL:
        return handle_draft_email(db, session_id, tenant_id, session_ctx, parsed)

    elif parsed.intent == Intent.SHOW_PDF:
        return handle_show_pdf(db, session_id, tenant_id, session_ctx, parsed)

    else:  # HELP
        return handle_help(session_ctx, last_invoice_list)


def handle_top_ar_to_chase(
    db: Session,
    session_id: str,
    tenant_id: str,
    session_ctx: Any,
    last_invoice_list: list[str],
) -> ChatResponse:
    """Handle TOP_AR_TO_CHASE intent."""
    # Fetch top invoices by priority
    invoices = get_invoices_with_scoring(
        db=db,
        tenant_id=tenant_id,
        overdue_only=False,
        min_balance=Decimal("0"),
        limit=5,
        offset=0,
        sort_by="priority_desc",
    )

    # Build chat items
    chat_items = []
    invoice_ids = []
    for inv in invoices:
        chat_items.append(
            ChatItem(
                type="invoice",
                id=inv["invoice_id"],
                title=f"Invoice {inv['doc_number']} - {inv['customer_name']}",
                subtitle=f"${inv['balance']:,.2f} | {inv['days_past_due']} days overdue | Priority: {inv['priority_score']}",
                metadata={
                    "invoice_id": inv["invoice_id"],
                    "doc_number": inv["doc_number"],
                    "balance": inv["balance"],
                    "days_past_due": inv["days_past_due"],
                    "priority_score": inv["priority_score"],
                },
            )
        )
        invoice_ids.append(inv["invoice_id"])

    # Update session context with invoice list
    update_session_context(
        db=db,
        session_id=session_id,
        last_invoice_list_json=json.dumps(invoice_ids),
        last_artifact_type="none",
    )

    # Build response
    message = f"Here are the top {len(invoices)} AR items to chase today (sorted by priority):\n\n"
    message += "Click on any invoice to view details, or ask me to 'open invoice [number]' or 'open the first/second one'."

    return ChatResponse(
        assistant_message=message,
        chat_items=chat_items,
        artifact=ArtifactPayload(type="none", title="", payload={}),
        context=ContextMemory(
            selected_invoice_id=session_ctx.last_selected_invoice_id,
            selected_customer_id=session_ctx.last_selected_customer_id,
            last_invoice_list=invoice_ids,
        ),
    )


def handle_overdue_invoices(
    db: Session,
    session_id: str,
    tenant_id: str,
    session_ctx: Any,
    parsed: ParsedIntent,
    last_invoice_list: list[str],
) -> ChatResponse:
    """Handle OVERDUE_INVOICES intent."""
    days_threshold = parsed.days_threshold or 5

    # Fetch overdue invoices
    invoices = get_invoices_with_scoring(
        db=db,
        tenant_id=tenant_id,
        overdue_only=True,
        min_balance=Decimal("0"),
        limit=10,
        offset=0,
        sort_by="priority_desc",
    )

    # Filter by days threshold
    filtered_invoices = [inv for inv in invoices if inv["days_past_due"] >= days_threshold]

    # Build chat items
    chat_items = []
    invoice_ids = []
    for inv in filtered_invoices:
        chat_items.append(
            ChatItem(
                type="invoice",
                id=inv["invoice_id"],
                title=f"Invoice {inv['doc_number']} - {inv['customer_name']}",
                subtitle=f"${inv['balance']:,.2f} | {inv['days_past_due']} days overdue | Priority: {inv['priority_score']}",
                metadata={
                    "invoice_id": inv["invoice_id"],
                    "doc_number": inv["doc_number"],
                    "balance": inv["balance"],
                    "days_past_due": inv["days_past_due"],
                    "priority_score": inv["priority_score"],
                },
            )
        )
        invoice_ids.append(inv["invoice_id"])

    # Update session context
    update_session_context(
        db=db,
        session_id=session_id,
        last_invoice_list_json=json.dumps(invoice_ids),
        last_artifact_type="none",
    )

    # Build response
    message = f"Found {len(filtered_invoices)} invoices overdue by {days_threshold}+ days:\n\n"
    message += "Click on any invoice to view details."

    return ChatResponse(
        assistant_message=message,
        chat_items=chat_items,
        artifact=ArtifactPayload(type="none", title="", payload={}),
        context=ContextMemory(
            selected_invoice_id=session_ctx.last_selected_invoice_id,
            selected_customer_id=session_ctx.last_selected_customer_id,
            last_invoice_list=invoice_ids,
        ),
    )


def handle_open_invoice(
    db: Session,
    session_id: str,
    tenant_id: str,
    session_ctx: Any,
    parsed: ParsedIntent,
    last_invoice_list: list[str],
) -> ChatResponse:
    """Handle OPEN_INVOICE intent."""
    # Determine invoice ID
    invoice_id = None

    if parsed.invoice_id:
        # Explicit ID provided
        invoice_id = parsed.invoice_id
    elif parsed.list_position and last_invoice_list:
        # Position reference like "open the second one"
        idx = parsed.list_position - 1
        if 0 <= idx < len(last_invoice_list):
            invoice_id = last_invoice_list[idx]

    if not invoice_id:
        return ChatResponse(
            assistant_message="Please specify an invoice number (e.g., 'open invoice 1032') or select from the list above (e.g., 'open the first one').",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=session_ctx.last_selected_invoice_id,
                selected_customer_id=session_ctx.last_selected_customer_id,
                last_invoice_list=last_invoice_list,
            ),
        )

    # Fetch invoice detail
    invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)

    if not invoice_detail:
        return ChatResponse(
            assistant_message=f"Invoice {invoice_id} not found. Please check the invoice number.",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=session_ctx.last_selected_invoice_id,
                selected_customer_id=session_ctx.last_selected_customer_id,
                last_invoice_list=last_invoice_list,
            ),
        )

    # Update session context
    update_session_context(
        db=db,
        session_id=session_id,
        last_selected_invoice_id=invoice_id,
        last_selected_customer_id=invoice_detail["customer_id"],
        last_artifact_type="invoice",
    )

    # Build artifact
    artifact = ArtifactPayload(
        type="invoice",
        title=f"Invoice {invoice_detail['doc_number']}",
        payload=invoice_detail,
    )

    message = f"Opened Invoice {invoice_detail['doc_number']} for {invoice_detail['customer_name']}. You can draft an email or download the PDF."

    return ChatResponse(
        assistant_message=message,
        chat_items=[],
        artifact=artifact,
        context=ContextMemory(
            selected_invoice_id=invoice_id,
            selected_customer_id=invoice_detail["customer_id"],
            last_invoice_list=last_invoice_list,
        ),
    )


def handle_draft_email(
    db: Session,
    session_id: str,
    tenant_id: str,
    session_ctx: Any,
    parsed: ParsedIntent,
) -> ChatResponse:
    """Handle DRAFT_EMAIL intent."""
    # Determine invoice ID (from message or context)
    invoice_id = parsed.invoice_id or session_ctx.last_selected_invoice_id

    if not invoice_id:
        return ChatResponse(
            assistant_message="Please select an invoice first by saying 'open invoice 1032' or similar.",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=None,
                selected_customer_id=None,
                last_invoice_list=[],
            ),
        )

    # Fetch invoice detail
    invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)

    if not invoice_detail:
        return ChatResponse(
            assistant_message=f"Invoice {invoice_id} not found.",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=session_ctx.last_selected_invoice_id,
                selected_customer_id=session_ctx.last_selected_customer_id,
                last_invoice_list=[],
            ),
        )

    # Generate email draft
    email_draft = generate_email_draft(
        invoice_id=invoice_id,
        doc_number=invoice_detail["doc_number"],
        customer_name=invoice_detail["customer_name"],
        balance=invoice_detail["balance"],
        due_date=invoice_detail["due_date"],
        days_past_due=invoice_detail["days_past_due"],
    )

    # Update session context
    update_session_context(
        db=db,
        session_id=session_id,
        last_artifact_type="email",
    )

    # Build artifact
    artifact = ArtifactPayload(
        type="email",
        title=f"Email Draft - Invoice {invoice_detail['doc_number']}",
        payload={
            "subject": email_draft.subject,
            "body": email_draft.body,
            "tone": email_draft.tone.value,
            "invoice_id": invoice_id,
            "invoice_number": invoice_detail["doc_number"],
        },
    )

    message = f"I've drafted a {email_draft.tone.value} reminder email for Invoice {invoice_detail['doc_number']}. You can copy the subject and body using the buttons."

    return ChatResponse(
        assistant_message=message,
        chat_items=[],
        artifact=artifact,
        context=ContextMemory(
            selected_invoice_id=invoice_id,
            selected_customer_id=invoice_detail["customer_id"],
            last_invoice_list=[],
        ),
    )


def handle_show_pdf(
    db: Session,
    session_id: str,
    tenant_id: str,
    session_ctx: Any,
    parsed: ParsedIntent,
) -> ChatResponse:
    """Handle SHOW_PDF intent."""
    # Determine invoice ID (from message or context)
    invoice_id = parsed.invoice_id or session_ctx.last_selected_invoice_id

    if not invoice_id:
        return ChatResponse(
            assistant_message="Please select an invoice first by saying 'open invoice 1032' or similar.",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=None,
                selected_customer_id=None,
                last_invoice_list=[],
            ),
        )

    # Fetch invoice detail
    invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)

    if not invoice_detail:
        return ChatResponse(
            assistant_message=f"Invoice {invoice_id} not found.",
            chat_items=[],
            artifact=ArtifactPayload(type="none", title="", payload={}),
            context=ContextMemory(
                selected_invoice_id=session_ctx.last_selected_invoice_id,
                selected_customer_id=session_ctx.last_selected_customer_id,
                last_invoice_list=[],
            ),
        )

    # Update session context
    update_session_context(
        db=db,
        session_id=session_id,
        last_artifact_type="pdf",
    )

    # Build artifact with PDF URL
    pdf_url = f"/api/collections/invoices/{invoice_id}/pdf"
    artifact = ArtifactPayload(
        type="pdf",
        title=f"Invoice {invoice_detail['doc_number']} PDF",
        payload={
            "filename": f"invoice_{invoice_detail['doc_number']}.pdf",
            "invoice_id": invoice_id,
            "invoice_number": invoice_detail["doc_number"],
        },
        url=pdf_url,
    )

    message = f"Here's the PDF viewer for Invoice {invoice_detail['doc_number']}. The PDF will be fetched from QuickBooks."

    return ChatResponse(
        assistant_message=message,
        chat_items=[],
        artifact=artifact,
        context=ContextMemory(
            selected_invoice_id=invoice_id,
            selected_customer_id=invoice_detail["customer_id"],
            last_invoice_list=[],
        ),
    )


def handle_help(session_ctx: Any, last_invoice_list: list[str]) -> ChatResponse:
    """Handle HELP intent."""
    message = """I can help you with AR collections! Try asking:

• "What AR should I chase today?"
• "Show invoices overdue more than 5 days"
• "Open invoice 1032" or "Open the first one"
• "Draft reminder email"
• "Show PDF"

I'll remember your context so you can say things like "draft email" after opening an invoice."""

    return ChatResponse(
        assistant_message=message,
        chat_items=[],
        artifact=ArtifactPayload(type="none", title="", payload={}),
        context=ContextMemory(
            selected_invoice_id=session_ctx.last_selected_invoice_id,
            selected_customer_id=session_ctx.last_selected_customer_id,
            last_invoice_list=last_invoice_list,
        ),
    )
