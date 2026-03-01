"""LLM-based composer for natural language responses."""

from app.copilot.factpack import FactPack
from app.copilot.validate import validate_composer_output
from app.llm.provider import LLMProvider
from app.llm.schemas import ComposerOutput


class LLMComposeError(RuntimeError):
    """Raised when LLM composition fails and deterministic fallback is needed."""


def compose_with_llm(
    factpack: FactPack,
    composer_prompt: str,
    provider: LLMProvider,
) -> ComposerOutput:
    """
    Compose response using LLM with FactPack grounding.

    Args:
        factpack: FactPack with all grounded facts
        composer_prompt: Composer system prompt from playbook
        provider: LLM provider instance

    Returns:
        ComposerOutput with assistant message and artifact
    """
    output, _ = compose_with_llm_debug(factpack, composer_prompt, provider, raise_on_error=False)
    return output


def compose_with_llm_debug(
    factpack: FactPack,
    composer_prompt: str,
    provider: LLMProvider,
    raise_on_error: bool = False,
) -> tuple[ComposerOutput, str]:
    """
    Compose response with metadata about which composer path was used.

    Returns:
        (ComposerOutput, "llm")
    Raises:
        LLMComposeError when raise_on_error=True and LLM output is invalid.
    """
    # Build messages for LLM
    messages = [
        {"role": "system", "content": composer_prompt},
        {
            "role": "user",
            "content": f"Generate a response based on these facts:\n\n{factpack.to_json()}",
        },
    ]

    # Define composer output schema
    schema = {
        "type": "object",
        "properties": {
            "assistant_message": {"type": "string"},
            "chat_items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "title": {"type": "string"},
                        "subtitle": {"type": ["string", "null"]},
                        "details": {"type": ["object", "null"]},
                    },
                    "required": ["id", "title"],
                },
            },
            "artifact": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["none", "invoice", "email", "pdf"],
                    },
                    "title": {"type": ["string", "null"]},
                    "payload": {"type": ["object", "null"]},
                    "url": {"type": ["string", "null"]},
                },
                "required": ["type"],
            },
            "suggested_prompts": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["assistant_message", "artifact"],
    }

    try:
        # Call LLM provider
        result = provider.generate_composer_output(messages, schema)

        # Parse into ComposerOutput
        output = ComposerOutput.model_validate(result)

        # Validate against FactPack (ensure no invented facts)
        validated_output = validate_composer_output(output, factpack)

        return validated_output, "llm"

    except Exception as e:
        if raise_on_error:
            raise LLMComposeError(str(e)) from e
        # LLM call failed - return error message
        return ComposerOutput(
            assistant_message=f"I encountered an error: {str(e)}. Please try again.",
            chat_items=[],
            artifact={"type": "none"},
            suggested_prompts=[],
        ), "llm"


def get_default_composer_prompt() -> str:
    """
    Get default composer prompt for LLM.

    Returns:
        Default composer system prompt
    """
    return """You are a helpful assistant for an AR collections copilot.

Your job is to compose natural language responses based ONLY on the facts provided in the FactPack.

CRITICAL GROUNDING RULES:
1. Use ONLY facts from the FactPack. DO NOT invent invoice amounts, dates, or customer names.
2. If a fact is not in the FactPack, say "I don't have that information" - never guess.
3. If you reference an invoice, customer, or amount, it MUST be from the FactPack.
4. Be concise and professional. Use a helpful, friendly tone.

FactPack structure:
- today: Current date
- user_message: User's original message
- intent: Parsed intent (TOP_AR_TO_CHASE, OVERDUE_INVOICES, etc.)
- session_context: Previous selections and context
- tool_results: Data from backend (invoice_list, invoice_detail, customer_detail)
- business_rules: Tone preferences and policies

Your response should include:

1. assistant_message: Natural language response (2-4 sentences)
   - Acknowledge what the user asked
   - Summarize key findings from tool_results
   - Suggest next actions if appropriate

2. chat_items: Array of structured items to display (optional)
   - For invoice lists: Include each invoice as a chat_item
   - Format: {id, title, subtitle, details}
   - id: invoice qbo_invoice_id
   - title: doc_number and customer name
   - subtitle: balance and days overdue
   - details: {amount, due_date, priority, etc.}

3. artifact: Object to display on left panel
   - type: "none", "invoice", "email", or "pdf"
   - For invoice: Include full invoice detail in payload
   - For email: Include {subject, body, tone, invoice_id} in payload
   - For pdf: Include {filename, url}
   - title: Display title for artifact

4. suggested_prompts: Array of 2-4 suggested next actions (optional)
   - e.g., ["Open the first invoice", "Draft reminder email", "Show PDF"]

Return JSON matching this schema:
{
  "assistant_message": "string",
  "chat_items": [...],
  "artifact": {"type": "none|invoice|email|pdf", "title": "...", "payload": {...}, "url": "..."},
  "suggested_prompts": [...]
}

Example for TOP_AR_TO_CHASE:

{
  "assistant_message": "I found 5 overdue invoices. The top priority is Invoice 1032 from Acme Corp with a balance of $2,450.00, overdue by 15 days.",
  "chat_items": [
    {
      "id": "145",
      "title": "Invoice 1032 - Acme Corp",
      "subtitle": "$2,450.00 • 15 days overdue",
      "details": {"priority": 85, "due_date": "2026-02-12"}
    }
  ],
  "artifact": {"type": "none"},
  "suggested_prompts": ["Open the first invoice", "Draft reminder email"]
}

Example for DRAFT_EMAIL with invoice context:

{
  "assistant_message": "I've drafted a friendly reminder email for Invoice 1032. You can review and edit it before sending.",
  "chat_items": [],
  "artifact": {
    "type": "email",
    "title": "Email Draft - Invoice 1032",
    "payload": {
      "subject": "Friendly Reminder: Invoice 1032 - Payment Due",
      "body": "Dear Acme Corp team,\\n\\nI hope this message finds you well.\\n\\nI'm reaching out regarding Invoice 1032 with an outstanding balance of $2,450.00, which was due on February 12, 2026.\\n\\nWe kindly request that you process payment at your earliest convenience...",
      "tone": "FRIENDLY",
      "invoice_id": "145"
    }
  },
  "suggested_prompts": ["Show PDF", "Try a firmer tone"]
}

Now compose a response based on the facts provided."""
