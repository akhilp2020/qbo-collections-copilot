"""Validation utilities for LLM outputs against FactPack."""

import re
from typing import Any

from app.copilot.factpack import FactPack
from app.llm.schemas import ArtifactType, ComposerOutput


def validate_composer_output(
    output: ComposerOutput, factpack: FactPack
) -> ComposerOutput:
    """
    Validate composer output against FactPack and sanitize if needed.

    This ensures the LLM hasn't invented facts that don't exist in the FactPack.
    If violations are found, the output is sanitized by removing/replacing
    the problematic content.

    Args:
        output: ComposerOutput from LLM
        factpack: FactPack with grounded facts

    Returns:
        Validated/sanitized ComposerOutput
    """
    # Validate invoice IDs in message
    valid_invoice_ids = factpack.get_invoice_ids()
    valid_invoice_refs = set(valid_invoice_ids)
    for invoice in factpack.tool_results.get("invoice_list", []):
        doc_number = invoice.get("doc_number")
        if doc_number is not None:
            valid_invoice_refs.add(str(doc_number))
    invoice_detail = factpack.tool_results.get("invoice_detail")
    if isinstance(invoice_detail, dict) and invoice_detail.get("doc_number") is not None:
        valid_invoice_refs.add(str(invoice_detail["doc_number"]))

    sanitized_message = _sanitize_invoice_ids(output.assistant_message, valid_invoice_refs)

    # Validate amounts in message
    valid_amounts = factpack.get_invoice_amounts()
    sanitized_message = _sanitize_amounts(sanitized_message, valid_amounts)

    # Validate artifact payload if it's an invoice or email
    sanitized_artifact = output.artifact

    if output.artifact.type.value == "invoice" and output.artifact.payload:
        invoice_id = output.artifact.payload.get("qbo_invoice_id")
        if invoice_id and invoice_id not in valid_invoice_ids:
            # Invalid invoice in artifact - replace with error
            sanitized_artifact = output.artifact.model_copy(
                update={
                    "type": ArtifactType.NONE,
                    "title": None,
                    "payload": None,
                    "url": None,
                }
            )
            sanitized_message = "I encountered an error retrieving that invoice. Please try again."

    if output.artifact.type.value == "email" and output.artifact.payload:
        # Check if email references an invoice that exists in FactPack
        invoice_id = output.artifact.payload.get("invoice_id")
        if invoice_id and invoice_id not in valid_invoice_ids:
            # Email references non-existent invoice - clear it
            sanitized_artifact = output.artifact.model_copy(
                update={
                    "type": ArtifactType.NONE,
                    "title": None,
                    "payload": None,
                    "url": None,
                }
            )
            sanitized_message = "I couldn't generate that email draft. Please select an invoice first."

    # Validate chat items - ensure invoice IDs are valid
    sanitized_chat_items = []
    for item in output.chat_items:
        # Check if item ID looks like an invoice ID and validate it
        if item.id in valid_invoice_ids or not _looks_like_invoice_id(item.id):
            sanitized_chat_items.append(item)
        # Otherwise skip this item (invented invoice)

    # Return sanitized output
    return ComposerOutput(
        assistant_message=sanitized_message,
        chat_items=sanitized_chat_items,
        artifact=sanitized_artifact,
        suggested_prompts=output.suggested_prompts,
    )


def _sanitize_invoice_ids(message: str, valid_ids: set[str]) -> str:
    """
    Remove or replace invoice IDs in message that aren't in valid_ids.

    Args:
        message: Assistant message text
        valid_ids: Set of valid invoice IDs from FactPack

    Returns:
        Sanitized message
    """
    if not message:
        return message

    valid_ids_lower = {invoice_id.lower() for invoice_id in valid_ids}
    pattern = re.compile(r"(?i)\binvoice\s+([A-Za-z-]*\d+[A-Za-z0-9-]*)")

    def replace_invalid(match: re.Match[str]) -> str:
        candidate = match.group(1)
        if candidate in valid_ids or candidate.lower() in valid_ids_lower:
            return match.group(0)
        return "invoice [redacted]"

    return pattern.sub(replace_invalid, message)


def _sanitize_amounts(message: str, valid_amounts: dict[str, float]) -> str:
    """
    Validate monetary amounts in message against FactPack.

    Args:
        message: Assistant message text
        valid_amounts: Dict of invoice_id -> valid balance

    Returns:
        Sanitized message
    """
    if not message:
        return message

    valid_values = list(valid_amounts.values())
    if not valid_values:
        return message

    amount_pattern = re.compile(r"\$[\d,]+(?:\.\d+)?")

    def parse_amount(token: str) -> float | None:
        try:
            return float(token.replace("$", "").replace(",", ""))
        except ValueError:
            return None

    def is_valid_amount(value: float) -> bool:
        return any(abs(value - valid) < 0.01 for valid in valid_values)

    def replace_invalid(match: re.Match[str]) -> str:
        token = match.group(0)
        parsed = parse_amount(token)
        if parsed is None:
            return token
        return token if is_valid_amount(parsed) else "$[redacted]"

    return amount_pattern.sub(replace_invalid, message)


def _looks_like_invoice_id(value: str) -> bool:
    """
    Check if a string looks like an invoice ID.

    Args:
        value: String to check

    Returns:
        True if it looks like an invoice ID
    """
    # Common patterns:
    # - All digits: "1234"
    # - Prefix with digits: "INV-1234", "INV1234"
    # - QBO format: "145" (QBO IDs)

    if value.isdigit():
        return True

    if re.match(r"^[A-Z]+-?\d+$", value):
        return True

    return False


def validate_router_output(router_dict: dict[str, Any]) -> bool:
    """
    Validate router output has required fields and valid values.

    Args:
        router_dict: Router output dictionary from LLM

    Returns:
        True if valid, False otherwise
    """
    # Check required fields
    if "intent" not in router_dict:
        return False

    # Check intent is in allowed list
    allowed_intents = [
        "TOP_AR_TO_CHASE",
        "OVERDUE_INVOICES",
        "OPEN_INVOICE",
        "DRAFT_EMAIL",
        "SHOW_PDF",
        "HELP",
        "UNKNOWN",
    ]

    if router_dict["intent"] not in allowed_intents:
        return False

    # Check params is dict (if present)
    if "params" in router_dict and not isinstance(router_dict["params"], dict):
        return False

    # Check artifact_request is valid (if present)
    if "artifact_request" in router_dict:
        allowed_artifacts = ["none", "invoice", "email", "pdf"]
        if router_dict["artifact_request"] not in allowed_artifacts:
            return False

    return True
