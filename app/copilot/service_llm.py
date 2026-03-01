"""LLM-enhanced copilot service - orchestrates routing, composition with LLM."""

import json
from typing import Any

from sqlalchemy.orm import Session

from app.collections.service import get_invoice_detail, get_invoices_with_scoring
from app.copilot.composer_llm import LLMComposeError, compose_with_llm_debug
from app.copilot.factpack import FactPack
from app.copilot.router_llm import route_with_llm_debug
from app.copilot.service import ChatResponse, handle_help
from app.copilot.templates import generate_email_draft
from app.core.config import get_runtime_llm_config
from app.core.logging import get_logger
from app.db.crud import get_or_create_playbook, get_or_create_session_context, update_session_context
from app.llm import NoopProvider
from app.llm.schemas import Intent

logger = get_logger(__name__)


def get_llm_provider(llm_enabled: bool):
    """
    Get LLM provider based on environment configuration.

    Returns:
        LLMProvider instance (OpenAI or Noop)
    """
    if llm_enabled:
        try:
            from app.llm.openai_provider import OpenAIProvider

            return OpenAIProvider()
        except (ValueError, ModuleNotFoundError) as exc:
            # OpenAI key/package not available - fall back to noop.
            logger.warning(f"LLM provider initialization failed, using deterministic fallback: {exc}")
            return NoopProvider()

    # Default to noop (deterministic)
    return NoopProvider()


def process_chat_message_with_llm(
    db: Session,
    session_id: str,
    tenant_id: str,
    user_message: str,
    use_llm: bool | None = None,
) -> ChatResponse:
    """
    Process chat message using LLM pipeline with grounding.

    Flow:
    1. Get session context and playbook
    2. Route with LLM (or fallback to deterministic)
    3. Execute tool calls based on intent
    4. Build FactPack with all grounded facts
    5. Compose response with LLM (or fallback to templates)
    6. Update session context
    7. Return structured response

    Args:
        db: Database session
        session_id: Chat session UUID
        tenant_id: Tenant ID
        user_message: User's message text

    Returns:
        ChatResponse with message, items, artifact, and context
    """
    # Get session context and playbook
    session_ctx = get_or_create_session_context(db, session_id, tenant_id)
    playbook = get_or_create_playbook(db, tenant_id)

    # Parse last invoice list from JSON
    last_invoice_list = []
    if session_ctx.last_invoice_list_json:
        try:
            last_invoice_list = json.loads(session_ctx.last_invoice_list_json)
        except json.JSONDecodeError:
            pass

    llm_cfg = get_runtime_llm_config()
    llm_available = bool(llm_cfg["enabled"])
    llm_requested = llm_available if use_llm is None else bool(use_llm)
    llm_enabled = llm_available and llm_requested
    provider = get_llm_provider(llm_enabled)

    pipeline = "llm" if llm_enabled else "deterministic"
    router_used = "deterministic"
    composer_used = "deterministic"
    fallback_reason = None

    if llm_enabled:
        router_output, routed_with = route_with_llm_debug(
            user_message=user_message,
            router_prompt=playbook.router_prompt,
            provider=provider,
        )
        router_used = routed_with
        if routed_with != "llm":
            fallback_reason = "router_fallback"
    else:
        router_output, _ = route_with_llm_debug(
            user_message=user_message,
            router_prompt=playbook.router_prompt,
            provider=NoopProvider(),
        )
        router_used = "deterministic"

    # Handle HELP intent with fallback
    if router_output.intent == Intent.HELP or router_output.intent == Intent.UNKNOWN:
        response = handle_help(session_ctx, last_invoice_list)
        response.meta = {
            "pipeline": pipeline,
            "router": router_used,
            "composer": "deterministic",
            "llm_enabled": llm_enabled,
            "llm_available": llm_available,
            "llm_requested": llm_requested,
            "fallback_reason": fallback_reason,
        }
        _log_pipeline(pipeline, router_used, "deterministic", llm_enabled, llm_available, llm_requested, fallback_reason)
        return response

    # Build FactPack
    factpack = FactPack()
    factpack.add_session_context(session_ctx, last_invoice_list)
    factpack.add_user_message(user_message)
    factpack.add_intent(router_output.intent.value)

    # Load tone preferences
    tone_prefs = {}
    if playbook.tone_prefs_json:
        try:
            tone_prefs = json.loads(playbook.tone_prefs_json)
        except json.JSONDecodeError:
            pass

    factpack.add_business_rule("tone_preferences", tone_prefs)

    # Execute tool calls based on intent
    _execute_tool_calls(db, tenant_id, router_output, factpack, session_ctx, last_invoice_list)

    # If LLM is disabled, use deterministic composition
    if not llm_enabled:
        response = _compose_deterministic(db, session_id, tenant_id, router_output, factpack, session_ctx, last_invoice_list)
        response.meta = {
            "pipeline": "deterministic",
            "router": "deterministic",
            "composer": "deterministic",
            "llm_enabled": False,
            "llm_available": llm_available,
            "llm_requested": llm_requested,
            "fallback_reason": None,
        }
        _log_pipeline("deterministic", "deterministic", "deterministic", False, llm_available, llm_requested, None)
        return response

    # Compose response with LLM and fall back deterministically on failures.
    try:
        composer_output, composed_with = compose_with_llm_debug(
            factpack=factpack,
            composer_prompt=playbook.composer_prompt,
            provider=provider,
            raise_on_error=True,
        )
        composer_used = composed_with
        _update_context_from_composer(db, session_id, composer_output, factpack)
    except LLMComposeError as exc:
        fallback_reason = "composer_fallback"
        response = _compose_deterministic(db, session_id, tenant_id, router_output, factpack, session_ctx, last_invoice_list)
        response.meta = {
            "pipeline": "deterministic",
            "router": router_used,
            "composer": "deterministic",
            "llm_enabled": llm_enabled,
            "llm_available": llm_available,
            "llm_requested": llm_requested,
            "fallback_reason": fallback_reason,
        }
        _log_pipeline(
            "deterministic",
            router_used,
            "deterministic",
            llm_enabled,
            llm_available,
            llm_requested,
            fallback_reason,
        )
        logger.warning(f"Composer LLM failed, used deterministic fallback: {exc}")
        return response

    # Convert to ChatResponse format
    from app.copilot.service import ArtifactPayload, ChatItem, ContextMemory

    # Convert chat items
    chat_items = [
        ChatItem(
            type="invoice",
            id=item.id,
            title=item.title,
            subtitle=item.subtitle or "",
            metadata=item.details or {},
        )
        for item in composer_output.chat_items
    ]

    # Convert artifact
    artifact = ArtifactPayload(
        type=composer_output.artifact.type.value,
        title=composer_output.artifact.title or "",
        payload=composer_output.artifact.payload or {},
        url=composer_output.artifact.url,
    )

    # Get updated context
    updated_ctx = db.query(type(session_ctx)).filter_by(id=session_id).first()
    last_list = []
    if updated_ctx and updated_ctx.last_invoice_list_json:
        try:
            last_list = json.loads(updated_ctx.last_invoice_list_json)
        except json.JSONDecodeError:
            pass

    context = ContextMemory(
        selected_invoice_id=updated_ctx.last_selected_invoice_id if updated_ctx else None,
        selected_customer_id=updated_ctx.last_selected_customer_id if updated_ctx else None,
        last_invoice_list=last_list,
    )

    response = ChatResponse(
        assistant_message=composer_output.assistant_message,
        chat_items=chat_items,
        artifact=artifact,
        context=context,
        meta={
            "pipeline": pipeline,
            "router": router_used,
            "composer": composer_used,
            "llm_enabled": llm_enabled,
            "llm_available": llm_available,
            "llm_requested": llm_requested,
            "fallback_reason": fallback_reason,
        },
    )
    _log_pipeline(
        pipeline,
        router_used,
        composer_used,
        llm_enabled,
        llm_available,
        llm_requested,
        fallback_reason,
    )
    return response


def _log_pipeline(
    pipeline: str,
    router: str,
    composer: str,
    llm_enabled: bool,
    llm_available: bool,
    llm_requested: bool,
    fallback_reason: str | None,
) -> None:
    """Emit structured pipeline logs without secrets."""
    logger.info(
        "Chat pipeline selected",
        extra={
            "chat.pipeline": pipeline,
            "router": router,
            "composer": composer,
            "llm_enabled": llm_enabled,
            "llm_available": llm_available,
            "llm_requested": llm_requested,
            "fallback_reason": fallback_reason,
        },
    )


def _execute_tool_calls(
    db: Session,
    tenant_id: str,
    router_output: Any,
    factpack: FactPack,
    session_ctx: Any,
    last_invoice_list: list[str],
) -> None:
    """Execute tool calls based on routed intent and add results to FactPack."""
    from decimal import Decimal

    intent = router_output.intent
    params = router_output.params

    if intent == Intent.TOP_AR_TO_CHASE:
        # Fetch top invoices
        invoices = get_invoices_with_scoring(
            db=db,
            tenant_id=tenant_id,
            overdue_only=False,
            min_balance=Decimal("0"),
            limit=5,
            offset=0,
            sort_by="priority_desc",
        )
        factpack.add_invoice_list(invoices)

    elif intent == Intent.OVERDUE_INVOICES:
        # Fetch overdue invoices
        days_threshold = params.min_days_overdue or 5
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
        filtered = [inv for inv in invoices if inv["days_past_due"] >= days_threshold]
        factpack.add_invoice_list(filtered)
        factpack.add_business_rule("min_days_overdue", days_threshold)

    elif intent == Intent.OPEN_INVOICE:
        # Determine invoice ID
        invoice_id = None
        if params.invoice_id:
            invoice_id = params.invoice_id
        elif params.ordinal and last_invoice_list:
            idx = params.ordinal - 1
            if 0 <= idx < len(last_invoice_list):
                invoice_id = last_invoice_list[idx]

        if invoice_id:
            invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)
            if invoice_detail:
                factpack.add_invoice_detail(invoice_detail)

    elif intent == Intent.DRAFT_EMAIL:
        # Get invoice detail from context or params
        invoice_id = params.invoice_id or session_ctx.last_selected_invoice_id
        if invoice_id:
            invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)
            if invoice_detail:
                factpack.add_invoice_detail(invoice_detail)
                # Add deterministic email as fallback data
                email_draft = generate_email_draft(
                    invoice_id=invoice_id,
                    doc_number=invoice_detail["doc_number"],
                    customer_name=invoice_detail["customer_name"],
                    balance=invoice_detail["balance"],
                    due_date=invoice_detail["due_date"],
                    days_past_due=invoice_detail["days_past_due"],
                )
                factpack.add_business_rule("fallback_email_subject", email_draft.subject)
                factpack.add_business_rule("fallback_email_body", email_draft.body)
                factpack.add_business_rule("suggested_tone", email_draft.tone.value)

    elif intent == Intent.SHOW_PDF:
        # Get invoice detail from context or params
        invoice_id = params.invoice_id or session_ctx.last_selected_invoice_id
        if invoice_id:
            invoice_detail = get_invoice_detail(db, tenant_id, invoice_id)
            if invoice_detail:
                factpack.add_invoice_detail(invoice_detail)
                factpack.add_business_rule("pdf_url", f"/api/collections/invoices/{invoice_id}/pdf")


def _update_context_from_composer(
    db: Session,
    session_id: str,
    composer_output: Any,
    factpack: FactPack,
) -> None:
    """Update session context based on composer output."""
    artifact_type = composer_output.artifact.type.value

    # Update invoice list if chat items present
    invoice_ids = [item.id for item in composer_output.chat_items]

    # Get selected invoice ID from artifact
    selected_invoice_id = None
    if artifact_type == "invoice" and composer_output.artifact.payload:
        selected_invoice_id = composer_output.artifact.payload.get("qbo_invoice_id")
    elif artifact_type == "email" and composer_output.artifact.payload:
        selected_invoice_id = composer_output.artifact.payload.get("invoice_id")
    elif artifact_type == "pdf" and composer_output.artifact.payload:
        selected_invoice_id = composer_output.artifact.payload.get("invoice_id")

    # Update context
    update_session_context(
        db=db,
        session_id=session_id,
        last_selected_invoice_id=selected_invoice_id,
        last_invoice_list_json=json.dumps(invoice_ids) if invoice_ids else None,
        last_artifact_type=artifact_type,
    )


def _compose_deterministic(
    db: Session,
    session_id: str,
    tenant_id: str,
    router_output: Any,
    factpack: FactPack,
    session_ctx: Any,
    last_invoice_list: list[str],
) -> ChatResponse:
    """Fall back to deterministic composition when LLM is disabled."""
    from app.copilot.service import (
        handle_draft_email,
        handle_open_invoice,
        handle_overdue_invoices,
        handle_show_pdf,
        handle_top_ar_to_chase,
    )

    # Convert router output params to ParsedIntent format
    from app.copilot.router import Intent as OldIntent
    from app.copilot.router import ParsedIntent

    # Map new Intent enum to old Intent enum
    intent_map = {
        Intent.TOP_AR_TO_CHASE: OldIntent.TOP_AR_TO_CHASE,
        Intent.OVERDUE_INVOICES: OldIntent.OVERDUE_INVOICES,
        Intent.OPEN_INVOICE: OldIntent.OPEN_INVOICE,
        Intent.DRAFT_EMAIL: OldIntent.DRAFT_EMAIL,
        Intent.SHOW_PDF: OldIntent.SHOW_PDF,
        Intent.HELP: OldIntent.HELP,
        Intent.UNKNOWN: OldIntent.HELP,
    }

    old_intent = intent_map.get(router_output.intent, OldIntent.HELP)

    parsed = ParsedIntent(
        intent=old_intent,
        days_threshold=router_output.params.min_days_overdue,
        invoice_id=router_output.params.invoice_id,
        list_position=router_output.params.ordinal,
    )

    # Call appropriate deterministic handler
    if old_intent == OldIntent.TOP_AR_TO_CHASE:
        return handle_top_ar_to_chase(db, session_id, tenant_id, session_ctx, last_invoice_list)
    elif old_intent == OldIntent.OVERDUE_INVOICES:
        return handle_overdue_invoices(db, session_id, tenant_id, session_ctx, parsed, last_invoice_list)
    elif old_intent == OldIntent.OPEN_INVOICE:
        return handle_open_invoice(db, session_id, tenant_id, session_ctx, parsed, last_invoice_list)
    elif old_intent == OldIntent.DRAFT_EMAIL:
        return handle_draft_email(db, session_id, tenant_id, session_ctx, parsed)
    elif old_intent == OldIntent.SHOW_PDF:
        return handle_show_pdf(db, session_id, tenant_id, session_ctx, parsed)
    else:
        return handle_help(session_ctx, last_invoice_list)
