"""Deterministic intent router for chat commands (no LLM)."""
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Intent(str, Enum):
    """Supported chat intents."""

    TOP_AR_TO_CHASE = "top_ar_to_chase"
    OVERDUE_INVOICES = "overdue_invoices"
    OPEN_INVOICE = "open_invoice"
    DRAFT_EMAIL = "draft_email"
    SHOW_PDF = "show_pdf"
    HELP = "help"


@dataclass
class ParsedIntent:
    """Parsed intent with extracted parameters."""

    intent: Intent
    invoice_id: Optional[str] = None
    days_threshold: Optional[int] = None
    list_position: Optional[int] = None  # 1-indexed position like "first", "second", "third"


def parse_days_threshold(message: str) -> Optional[int]:
    """Extract days threshold from message like 'more than 5 days' or 'overdue > 5 days'.

    Args:
        message: User message

    Returns:
        Days threshold as integer, or None if not found
    """
    # Pattern: "more than X days", "> X days", "overdue X days"
    patterns = [
        r"more\s+than\s+(\d+)\s+days?",
        r">\s*(\d+)\s+days?",
        r"overdue\s+(\d+)\s+days?",
        r"(\d+)\+?\s+days?\s+overdue",
    ]

    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return int(match.group(1))

    return None


def parse_list_position(message: str) -> Optional[int]:
    """Extract list position from message like 'first', 'second', '1st', '2nd'.

    Args:
        message: User message

    Returns:
        1-indexed position, or None if not found
    """
    # Pattern: "open the first", "show second one", "1st", "2nd", "third"
    position_map = {
        "first": 1,
        "1st": 1,
        "second": 2,
        "2nd": 2,
        "third": 3,
        "3rd": 3,
        "fourth": 4,
        "4th": 4,
        "fifth": 5,
        "5th": 5,
    }

    lower_msg = message.lower()
    for key, value in position_map.items():
        if key in lower_msg:
            return value

    return None


def parse_invoice_id(message: str) -> Optional[str]:
    """Extract explicit invoice ID from message.

    Matches patterns like 'invoice 1032', 'open 1045', or standalone numbers that look like IDs.

    Args:
        message: User message

    Returns:
        Invoice ID as string, or None if not found
    """
    # Pattern: "invoice 1032", "open 1045", etc.
    # Also match standalone 4-digit numbers (common invoice pattern)
    patterns = [
        # Require at least one digit to avoid matching words like "invoice" or "the".
        r"invoice\s+([A-Za-z-]*\d+[A-Za-z0-9-]*)",
        r"open\s+([A-Za-z-]*\d+[A-Za-z0-9-]*)",
        r"show\s+([A-Za-z-]*\d+[A-Za-z0-9-]*)",
        r"\b(\d{4,})\b",  # 4+ digit number
    ]

    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            return match.group(1)

    return None


def route_intent(message: str) -> ParsedIntent:
    """Route user message to intent using deterministic keyword matching.

    No LLM required - uses simple keyword detection and regex parsing.

    Args:
        message: User message text

    Returns:
        ParsedIntent with detected intent and extracted parameters

    Examples:
        >>> route_intent("What AR should I chase today?")
        ParsedIntent(intent=Intent.TOP_AR_TO_CHASE)

        >>> route_intent("Show invoices overdue more than 5 days")
        ParsedIntent(intent=Intent.OVERDUE_INVOICES, days_threshold=5)

        >>> route_intent("Open invoice 1032")
        ParsedIntent(intent=Intent.OPEN_INVOICE, invoice_id="1032")

        >>> route_intent("Open the second one")
        ParsedIntent(intent=Intent.OPEN_INVOICE, list_position=2)

        >>> route_intent("Draft reminder email")
        ParsedIntent(intent=Intent.DRAFT_EMAIL)
    """
    lower_msg = message.lower()
    invoice_id = parse_invoice_id(message)
    position = parse_list_position(message)
    days = parse_days_threshold(message)
    has_invoice_word = "invoice" in lower_msg
    has_show_verb = "show" in lower_msg
    has_open_verb = any(keyword in lower_msg for keyword in ["open", "view", "details"])
    is_explicit_open = has_open_verb or (has_show_verb and (invoice_id is not None or position is not None))

    # Intent: TOP_AR_TO_CHASE
    # Keywords: "chase", "top ar", "highest value", "collect today", "priority"
    if any(
        keyword in lower_msg
        for keyword in ["chase", "top ar", "highest value", "collect today", "priority", "top invoices"]
    ):
        if "overdue" not in lower_msg:  # Avoid conflict with OVERDUE_INVOICES
            return ParsedIntent(intent=Intent.TOP_AR_TO_CHASE)

    # Intent: OVERDUE_INVOICES
    # Keywords: "overdue", "pending", "past due"
    # May include days threshold
    if any(keyword in lower_msg for keyword in ["overdue", "pending", "past due"]) or (
        has_invoice_word and days is not None and not is_explicit_open
    ):
        if not is_explicit_open:
            return ParsedIntent(intent=Intent.OVERDUE_INVOICES, days_threshold=days or 5)

    # Intent: DRAFT_EMAIL
    # Keywords: "draft", "email", "reminder email", "write email"
    if any(keyword in lower_msg for keyword in ["draft", "write email", "reminder email"]) and (
        "email" in lower_msg or "reminder" in lower_msg
    ):
        return ParsedIntent(intent=Intent.DRAFT_EMAIL, invoice_id=invoice_id)

    # Intent: SHOW_PDF
    # Keywords: "pdf", "download pdf", "show pdf", "invoice pdf"
    if "pdf" in lower_msg:
        return ParsedIntent(intent=Intent.SHOW_PDF, invoice_id=invoice_id)

    # Intent: OPEN_INVOICE
    # Keywords: "open", "show", "view", "details"
    # Can specify invoice ID directly or use list position ("open the second one")
    if is_explicit_open:
        return ParsedIntent(intent=Intent.OPEN_INVOICE, invoice_id=invoice_id, list_position=position)

    # Default: HELP
    return ParsedIntent(intent=Intent.HELP)
