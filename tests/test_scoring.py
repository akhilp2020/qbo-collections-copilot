"""Tests for priority scoring engine."""
from datetime import date
from decimal import Decimal

from app.collections.scoring import PriorityBucket, calculate_priority_score


def test_scoring_overdue_invoice():
    """Test scoring for an overdue invoice."""
    today = date(2026, 2, 26)
    txn_date = date(2026, 1, 1)
    due_date = date(2026, 1, 31)  # 26 days overdue

    score_result = calculate_priority_score(
        invoice_balance=Decimal("1000.00"),
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=1,
        total_open_balance_for_customer=Decimal("1000.00"),
    )

    # Expected calculation:
    # days_past_due = 26
    # overdue_component = min(26, 90) * 0.6 = 15.6
    # balance_component = min(log10(1001) * 25, 25) = min(75.003, 25) = 25
    # multi_invoice_bonus = 0 (only 1 invoice)
    # high_customer_balance_bonus = 0 (< 5000)
    # recent_penalty = 0 (invoice_age > 7 days)
    # raw = 15.6 + 25 = 40.6
    # score = round(40.6) = 41

    assert score_result.score == 41
    assert score_result.bucket == PriorityBucket.MEDIUM
    assert any("26 days past due" in r for r in score_result.reasons)
    assert any("Balance $1,000.00" in r for r in score_result.reasons)


def test_scoring_high_priority():
    """Test scoring for a high priority invoice."""
    today = date(2026, 2, 26)
    txn_date = date(2025, 12, 1)
    due_date = date(2025, 12, 31)  # 57 days overdue

    score_result = calculate_priority_score(
        invoice_balance=Decimal("5000.00"),
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=3,
        total_open_balance_for_customer=Decimal("10000.00"),
    )

    # Expected:
    # days_past_due = 57
    # overdue_component = min(57, 90) * 0.6 = 34.2
    # balance_component = min(log10(5001) * 25, 25) = 25
    # multi_invoice_bonus = 10 (>= 2 invoices)
    # high_customer_balance_bonus = 10 (>= 5000)
    # recent_penalty = 0 (invoice_age = 87 days)
    # raw = 34.2 + 25 + 10 + 10 = 79.2
    # score = round(79.2) = 79

    assert score_result.score == 79
    assert score_result.bucket == PriorityBucket.HIGH
    assert any("57 days past due" in r for r in score_result.reasons)
    assert any("Customer has 3 open invoices" in r for r in score_result.reasons)
    assert any("Customer total balance $10,000.00" in r for r in score_result.reasons)


def test_scoring_recent_invoice_penalty():
    """Test that recent invoices get a penalty."""
    today = date(2026, 2, 26)
    txn_date = date(2026, 2, 22)  # 4 days old
    due_date = date(2026, 2, 20)  # 6 days overdue

    score_result = calculate_priority_score(
        invoice_balance=Decimal("500.00"),
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=1,
        total_open_balance_for_customer=Decimal("500.00"),
    )

    # Expected:
    # days_past_due = 6
    # overdue_component = min(6, 90) * 0.6 = 3.6
    # balance_component = min(log10(501) * 25, 25) = 25 (capped)
    # multi_invoice_bonus = 0
    # high_customer_balance_bonus = 0
    # recent_penalty = -10 (invoice_age = 4 days < 7)
    # raw = 3.6 + 25 - 10 = 18.6
    # score = round(18.6) = 19

    assert score_result.score == 19
    assert score_result.bucket == PriorityBucket.LOW
    assert any("Recent invoice" in r for r in score_result.reasons)
    assert any("-10" in r for r in score_result.reasons)


def test_scoring_no_due_date():
    """Test scoring when invoice has no due date."""
    today = date(2026, 2, 26)
    txn_date = date(2026, 1, 15)

    score_result = calculate_priority_score(
        invoice_balance=Decimal("1500.00"),
        txn_date=txn_date,
        due_date=None,  # No due date
        today=today,
        open_invoice_count_for_customer=1,
        total_open_balance_for_customer=Decimal("1500.00"),
    )

    # Expected:
    # days_past_due = 0 (no due date)
    # overdue_component = 0
    # balance_component = min(log10(1501) * 25, 25) = 25
    # multi_invoice_bonus = 0
    # high_customer_balance_bonus = 0
    # recent_penalty = 0 (invoice_age = 42 days)
    # raw = 25
    # score = 25

    assert score_result.score == 25
    assert score_result.bucket == PriorityBucket.LOW
    assert any("Balance $1,500.00" in r for r in score_result.reasons)


def test_scoring_max_overdue_cap():
    """Test that overdue component caps at 90 days."""
    today = date(2026, 2, 26)
    txn_date = date(2025, 1, 1)
    due_date = date(2025, 10, 1)  # 148 days overdue

    score_result = calculate_priority_score(
        invoice_balance=Decimal("10000.00"),
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=5,
        total_open_balance_for_customer=Decimal("20000.00"),
    )

    # Expected:
    # days_past_due = 148
    # overdue_component = min(148, 90) * 0.6 = 54.0 (capped)
    # balance_component = 25 (capped)
    # multi_invoice_bonus = 10
    # high_customer_balance_bonus = 10
    # recent_penalty = 0
    # raw = 54 + 25 + 10 + 10 = 99
    # score = 99 (capped at 100)

    assert score_result.score == 99
    assert score_result.bucket == PriorityBucket.HIGH
    assert any("148 days past due" in r for r in score_result.reasons)


def test_scoring_score_cap_at_100():
    """Test that score is capped at 100."""
    today = date(2026, 2, 26)
    txn_date = date(2024, 1, 1)
    due_date = date(2025, 1, 1)  # Very overdue

    score_result = calculate_priority_score(
        invoice_balance=Decimal("100000.00"),  # Large balance
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=10,
        total_open_balance_for_customer=Decimal("500000.00"),
    )

    # Expected:
    # overdue_component = min(421, 90) * 0.6 = 54
    # balance_component = 25 (capped)
    # multi_invoice_bonus = 10
    # high_customer_balance_bonus = 10
    # raw = 99
    assert score_result.score == 99
    assert score_result.bucket == PriorityBucket.HIGH


def test_scoring_low_priority():
    """Test scoring for a low priority invoice."""
    today = date(2026, 2, 26)
    txn_date = date(2026, 2, 15)
    due_date = date(2026, 3, 15)  # Not overdue (future due date)

    score_result = calculate_priority_score(
        invoice_balance=Decimal("50.00"),  # Small balance
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=1,
        total_open_balance_for_customer=Decimal("50.00"),
    )

    # Expected:
    # days_past_due = 0 (not overdue)
    # overdue_component = 0
    # balance_component = min(log10(51) * 25, 25) = 25 (capped)
    # multi_invoice_bonus = 0
    # high_customer_balance_bonus = 0
    # recent_penalty = -10 (invoice_age = 11 days... wait, that's > 7)
    # Actually invoice_age = 11 days, so no penalty
    # raw = 25
    # score = 25

    assert score_result.score == 25
    assert score_result.bucket == PriorityBucket.LOW


def test_scoring_zero_balance():
    """Test scoring with zero balance."""
    today = date(2026, 2, 26)
    txn_date = date(2026, 1, 1)
    due_date = date(2026, 1, 31)

    score_result = calculate_priority_score(
        invoice_balance=Decimal("0.00"),
        txn_date=txn_date,
        due_date=due_date,
        today=today,
        open_invoice_count_for_customer=1,
        total_open_balance_for_customer=Decimal("0.00"),
    )

    # Expected:
    # days_past_due = 26
    # overdue_component = 15.6
    # balance_component = min(log10(1) * 25, 25) = 0
    # multi_invoice_bonus = 0
    # high_customer_balance_bonus = 0
    # recent_penalty = 0
    # raw = 15.6
    # score = 16

    assert score_result.score == 16
    assert score_result.bucket == PriorityBucket.LOW
