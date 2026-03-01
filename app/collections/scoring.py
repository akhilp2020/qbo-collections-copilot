"""Priority scoring engine for collections."""
import math
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import NamedTuple


class PriorityBucket(str, Enum):
    """Priority bucket classification."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class PriorityScore(NamedTuple):
    """Priority score result."""

    score: int
    bucket: PriorityBucket
    reasons: list[str]


def calculate_priority_score(
    invoice_balance: Decimal,
    txn_date: date,
    due_date: date | None,
    today: date,
    open_invoice_count_for_customer: int,
    total_open_balance_for_customer: Decimal,
) -> PriorityScore:
    """Calculate priority score for an invoice.

    Scoring formula (deterministic):
    - base = 0
    - overdue_component = min(days_past_due, 90) * 0.6
    - balance_component = min(log10(balance+1) * 25, 25)
    - multi_invoice_bonus = 10 if open_invoice_count_for_customer >= 2 else 0
    - high_customer_balance_bonus = 10 if total_open_balance_for_customer >= 5000 else 0
    - recent_penalty = -10 if invoice_age_days < 7 else 0
    - score = clamp(round(sum of above), 0, 100)

    Args:
        invoice_balance: Invoice balance (remaining amount due)
        txn_date: Invoice transaction date
        due_date: Invoice due date (optional)
        today: Current date for calculation
        open_invoice_count_for_customer: Number of open invoices for this customer
        total_open_balance_for_customer: Total balance across all customer invoices

    Returns:
        PriorityScore with score, bucket, and reasons
    """
    # Calculate days past due
    if due_date:
        days_past_due = max(0, (today - due_date).days)
    else:
        # No due date - treat as not overdue
        days_past_due = 0

    # Calculate invoice age
    invoice_age_days = (today - txn_date).days

    # Scoring components
    base = 0
    reasons = []

    # 1. Overdue component
    overdue_component = min(days_past_due, 90) * 0.6
    if days_past_due > 0:
        reasons.append(f"{days_past_due} days past due (+{overdue_component:.1f})")

    # 2. Balance component
    balance_float = float(invoice_balance)
    balance_component = min(math.log10(balance_float + 1) * 25, 25)
    if balance_component > 0:
        reasons.append(f"Balance ${balance_float:,.2f} (+{balance_component:.1f})")

    # 3. Multi-invoice bonus
    multi_invoice_bonus = 10 if open_invoice_count_for_customer >= 2 else 0
    if multi_invoice_bonus > 0:
        reasons.append(f"Customer has {open_invoice_count_for_customer} open invoices (+{multi_invoice_bonus})")

    # 4. High customer balance bonus
    customer_balance_float = float(total_open_balance_for_customer)
    high_customer_balance_bonus = 10 if customer_balance_float >= 5000 else 0
    if high_customer_balance_bonus > 0:
        reasons.append(f"Customer total balance ${customer_balance_float:,.2f} (+{high_customer_balance_bonus})")

    # 5. Recent penalty
    recent_penalty = -10 if invoice_age_days < 7 else 0
    if recent_penalty < 0:
        reasons.append(f"Recent invoice ({invoice_age_days} days old) ({recent_penalty})")

    # Calculate final score
    raw_score = (
        base
        + overdue_component
        + balance_component
        + multi_invoice_bonus
        + high_customer_balance_bonus
        + recent_penalty
    )

    # Clamp to 0-100 and round
    score = max(0, min(100, round(raw_score)))

    # Determine bucket
    if score >= 70:
        bucket = PriorityBucket.HIGH
    elif score >= 40:
        bucket = PriorityBucket.MEDIUM
    else:
        bucket = PriorityBucket.LOW

    return PriorityScore(score=score, bucket=bucket, reasons=reasons)
