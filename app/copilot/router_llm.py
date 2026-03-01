"""LLM-based router with deterministic fallback."""

from typing import Optional

from app.copilot.router import route_intent as deterministic_route
from app.copilot.validate import validate_router_output
from app.llm.provider import LLMProvider
from app.llm.schemas import ArtifactRequest, Intent, RouterOutput


def route_with_llm(
    user_message: str,
    router_prompt: str,
    provider: LLMProvider,
) -> RouterOutput:
    """
    Route user message using LLM with fallback to deterministic router.

    Args:
        user_message: User's message text
        router_prompt: Router system prompt from playbook
        provider: LLM provider instance

    Returns:
        RouterOutput with intent and parameters
    """
    output, _ = route_with_llm_debug(user_message, router_prompt, provider)
    return output


def route_with_llm_debug(
    user_message: str,
    router_prompt: str,
    provider: LLMProvider,
) -> tuple[RouterOutput, str]:
    """
    Route user message with metadata about which router path was used.

    Returns:
        (RouterOutput, "llm" | "deterministic")
    """
    # Build messages for LLM
    messages = [
        {"role": "system", "content": router_prompt},
        {"role": "user", "content": user_message},
    ]

    # Define router output schema
    schema = {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": [
                    "TOP_AR_TO_CHASE",
                    "OVERDUE_INVOICES",
                    "OPEN_INVOICE",
                    "DRAFT_EMAIL",
                    "SHOW_PDF",
                    "HELP",
                    "UNKNOWN",
                ],
            },
            "params": {
                "type": "object",
                "properties": {
                    "min_days_overdue": {"type": ["integer", "null"]},
                    "invoice_id": {"type": ["string", "null"]},
                    "ordinal": {"type": ["integer", "null"]},
                    "tone": {
                        "type": ["string", "null"],
                        "enum": ["FRIENDLY", "FIRM", "FINAL", None],
                    },
                },
            },
            "artifact_request": {
                "type": "string",
                "enum": ["none", "invoice", "email", "pdf"],
            },
        },
        "required": ["intent"],
    }

    try:
        # Call LLM provider
        result = provider.generate_router_output(messages, schema)

        # Validate output
        if validate_router_output(result):
            # Parse into RouterOutput
            parsed = RouterOutput.model_validate(result)
            if parsed.intent == Intent.UNKNOWN:
                return _fallback_to_deterministic(user_message), "deterministic"
            return parsed, "llm"
        else:
            # Invalid output - fall back to deterministic
            return _fallback_to_deterministic(user_message), "deterministic"

    except Exception:
        # LLM call failed - fall back to deterministic
        return _fallback_to_deterministic(user_message), "deterministic"


def _fallback_to_deterministic(user_message: str) -> RouterOutput:
    """
    Fall back to deterministic keyword-based routing.

    Args:
        user_message: User's message text

    Returns:
        RouterOutput from deterministic router
    """
    # Use existing deterministic router from Milestone B
    parsed = deterministic_route(user_message)

    intent_map = {
        "top_ar_to_chase": Intent.TOP_AR_TO_CHASE,
        "overdue_invoices": Intent.OVERDUE_INVOICES,
        "open_invoice": Intent.OPEN_INVOICE,
        "draft_email": Intent.DRAFT_EMAIL,
        "show_pdf": Intent.SHOW_PDF,
        "help": Intent.HELP,
    }
    mapped_intent = intent_map.get(parsed.intent.value, Intent.UNKNOWN)

    artifact_map = {
        Intent.OPEN_INVOICE: ArtifactRequest.INVOICE,
        Intent.DRAFT_EMAIL: ArtifactRequest.EMAIL,
        Intent.SHOW_PDF: ArtifactRequest.PDF,
    }

    # Convert to RouterOutput schema
    return RouterOutput(
        intent=mapped_intent,
        params={
            "min_days_overdue": parsed.days_threshold,
            "invoice_id": parsed.invoice_id,
            "ordinal": parsed.list_position,
            "tone": None,  # Deterministic router doesn't extract tone
        },
        artifact_request=artifact_map.get(mapped_intent, ArtifactRequest.NONE),
    )


def get_default_router_prompt() -> str:
    """
    Get default router prompt for LLM.

    Returns:
        Default router system prompt
    """
    return """You are a routing assistant for an AR collections copilot.

Your job is to parse user messages and identify the intent and extract parameters.

Supported intents:
- TOP_AR_TO_CHASE: User wants to see top priority invoices to chase
- OVERDUE_INVOICES: User wants to see overdue invoices (may specify min days)
- OPEN_INVOICE: User wants to open/view a specific invoice (by ID or ordinal like "first", "second")
- DRAFT_EMAIL: User wants to draft a reminder email (may specify tone)
- SHOW_PDF: User wants to see invoice PDF
- HELP: User needs help or intent is unclear
- UNKNOWN: Cannot determine intent

Parameters to extract:
- min_days_overdue: Integer for OVERDUE_INVOICES (default 5 if not specified)
- invoice_id: String invoice ID for OPEN_INVOICE, DRAFT_EMAIL, SHOW_PDF
- ordinal: Integer position (1-indexed) for OPEN_INVOICE when user says "first", "second", etc.
- tone: "FRIENDLY", "FIRM", or "FINAL" for DRAFT_EMAIL if user specifies

Artifact request:
- "invoice" for OPEN_INVOICE
- "email" for DRAFT_EMAIL
- "pdf" for SHOW_PDF
- "none" for others

Return your response as JSON matching this schema:
{
  "intent": "TOP_AR_TO_CHASE|OVERDUE_INVOICES|OPEN_INVOICE|DRAFT_EMAIL|SHOW_PDF|HELP|UNKNOWN",
  "params": {
    "min_days_overdue": number or null,
    "invoice_id": "string" or null,
    "ordinal": number or null,
    "tone": "FRIENDLY|FIRM|FINAL" or null
  },
  "artifact_request": "none|invoice|email|pdf"
}

Examples:

User: "What AR should I chase today?"
{
  "intent": "TOP_AR_TO_CHASE",
  "params": {},
  "artifact_request": "none"
}

User: "Show invoices overdue more than 10 days"
{
  "intent": "OVERDUE_INVOICES",
  "params": {"min_days_overdue": 10},
  "artifact_request": "none"
}

User: "Open invoice INV-1032"
{
  "intent": "OPEN_INVOICE",
  "params": {"invoice_id": "INV-1032"},
  "artifact_request": "invoice"
}

User: "Open the second one"
{
  "intent": "OPEN_INVOICE",
  "params": {"ordinal": 2},
  "artifact_request": "invoice"
}

User: "Draft a firm reminder email"
{
  "intent": "DRAFT_EMAIL",
  "params": {"tone": "FIRM"},
  "artifact_request": "email"
}

Now route the user's message."""
