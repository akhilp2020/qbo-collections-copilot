"""Deterministic email template generation based on invoice data."""
from dataclasses import dataclass
from enum import Enum


class EmailTone(str, Enum):
    """Email tone based on days past due."""

    FRIENDLY = "friendly"
    FIRM = "firm"
    FINAL = "final"


@dataclass
class EmailDraft:
    """Generated email draft with metadata."""

    subject: str
    body: str
    tone: EmailTone
    invoice_id: str


def get_email_tone(days_past_due: int) -> EmailTone:
    """Determine email tone based on days past due.

    Args:
        days_past_due: Number of days invoice is overdue

    Returns:
        EmailTone enum value

    Tone Buckets:
        1-7 days: friendly
        8-30 days: firm
        30+ days: final
    """
    if days_past_due <= 7:
        return EmailTone.FRIENDLY
    elif days_past_due <= 30:
        return EmailTone.FIRM
    else:
        return EmailTone.FINAL


def generate_email_draft(
    invoice_id: str,
    doc_number: str,
    customer_name: str,
    balance: float,
    due_date: str,
    days_past_due: int,
) -> EmailDraft:
    """Generate deterministic email draft based on invoice data.

    No LLM required - uses template-based generation with tone selection.

    Args:
        invoice_id: QuickBooks invoice ID
        doc_number: Invoice document number (display number)
        customer_name: Customer display name
        balance: Outstanding balance
        due_date: Original due date (ISO format)
        days_past_due: Number of days overdue

    Returns:
        EmailDraft with subject, body, and tone
    """
    tone = get_email_tone(days_past_due)
    balance_str = f"${balance:,.2f}"

    # Subject line templates
    if tone == EmailTone.FRIENDLY:
        subject = f"Friendly Reminder: Invoice {doc_number} - Payment Due"
    elif tone == EmailTone.FIRM:
        subject = f"Payment Required: Invoice {doc_number} - {days_past_due} Days Overdue"
    else:  # FINAL
        subject = f"URGENT: Final Notice - Invoice {doc_number} - {days_past_due} Days Overdue"

    # Body templates
    if tone == EmailTone.FRIENDLY:
        body = f"""Dear {customer_name} team,

I hope this message finds you well.

I'm reaching out regarding Invoice {doc_number} with an outstanding balance of {balance_str}, which was due on {due_date}.

We kindly request that you process payment at your earliest convenience. If you have any questions or need a copy of the invoice, please don't hesitate to reach out.

Thank you for your prompt attention to this matter.

Best regards,
AR Collections Team"""

    elif tone == EmailTone.FIRM:
        body = f"""Dear {customer_name} team,

This is a payment reminder for Invoice {doc_number} with an outstanding balance of {balance_str}.

This invoice was due on {due_date} and is now {days_past_due} days overdue. We request immediate payment to bring your account current.

If payment has already been sent, please provide confirmation. If there are any issues preventing payment, please contact us immediately to discuss payment arrangements.

Please remit payment within the next 5 business days to avoid further collection action.

Best regards,
AR Collections Team"""

    else:  # FINAL
        body = f"""Dear {customer_name} team,

This is a FINAL NOTICE regarding Invoice {doc_number} with an outstanding balance of {balance_str}.

This invoice was due on {due_date} and is now {days_past_due} days overdue. Despite previous reminders, payment has not been received.

IMMEDIATE ACTION REQUIRED:
- Payment must be received within 48 hours
- Failure to remit payment may result in:
  • Suspension of services
  • Referral to collections agency
  • Legal action to recover the debt

If you have already sent payment, please provide confirmation immediately. If there are extenuating circumstances, contact us within 24 hours to discuss payment arrangements.

This is a serious matter that requires your immediate attention.

Regards,
AR Collections Team"""

    return EmailDraft(subject=subject, body=body, tone=tone, invoice_id=invoice_id)
