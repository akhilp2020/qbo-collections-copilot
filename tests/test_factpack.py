"""Unit tests for FactPack builder."""

import json
from datetime import date

import pytest

from app.copilot.factpack import FactPack
from app.db.models import SessionContext


def test_factpack_initialization():
    """Test that FactPack initializes correctly."""
    fp = FactPack()

    assert fp.session_context is None
    assert fp.user_message is None
    assert fp.intent is None
    assert fp.tool_results == {}
    assert fp.business_rules == {}
    assert isinstance(fp.today, date)


def test_factpack_add_session_context():
    """Test adding session context to FactPack."""
    fp = FactPack()

    # Create mock session context
    from datetime import datetime
    from app.db.models import generate_uuid

    session_ctx = SessionContext(
        id=generate_uuid(),
        tenant_id="tenant-123",
        last_selected_invoice_id="145",
        last_selected_customer_id="67",
        last_invoice_list_json=json.dumps(["145", "146"]),
        last_artifact_type="invoice",
        updated_at=datetime.utcnow(),
        created_at=datetime.utcnow(),
    )

    fp.add_session_context(session_ctx, ["145", "146"])

    assert fp.session_context is not None
    assert fp.session_context["session_id"] == session_ctx.id
    assert fp.session_context["last_selected_invoice_id"] == "145"
    assert fp.session_context["last_invoice_list"] == ["145", "146"]


def test_factpack_add_invoice_list():
    """Test adding invoice list to FactPack."""
    fp = FactPack()

    invoices = [
        {"qbo_invoice_id": "145", "doc_number": "1032", "balance": 2450.0, "days_past_due": 15},
        {"qbo_invoice_id": "146", "doc_number": "1033", "balance": 1200.0, "days_past_due": 8},
    ]

    fp.add_invoice_list(invoices)

    assert "invoice_list" in fp.tool_results
    assert len(fp.tool_results["invoice_list"]) == 2


def test_factpack_add_invoice_detail():
    """Test adding invoice detail to FactPack."""
    fp = FactPack()

    invoice = {
        "qbo_invoice_id": "145",
        "doc_number": "1032",
        "customer_name": "Acme Corp",
        "balance": 2450.0,
        "days_past_due": 15,
        "priority_score": 85,
    }

    fp.add_invoice_detail(invoice)

    assert "invoice_detail" in fp.tool_results
    assert fp.tool_results["invoice_detail"]["qbo_invoice_id"] == "145"


def test_factpack_to_dict():
    """Test converting FactPack to dictionary."""
    fp = FactPack()
    fp.add_user_message("What AR should I chase?")
    fp.add_intent("TOP_AR_TO_CHASE")
    fp.add_business_rule("test_rule", "test_value")

    result = fp.to_dict()

    assert "today" in result
    assert result["user_message"] == "What AR should I chase?"
    assert result["intent"] == "TOP_AR_TO_CHASE"
    assert result["business_rules"]["test_rule"] == "test_value"


def test_factpack_to_json():
    """Test converting FactPack to JSON string."""
    fp = FactPack()
    fp.add_user_message("Test message")

    json_str = fp.to_json()

    assert isinstance(json_str, str)
    parsed = json.loads(json_str)
    assert parsed["user_message"] == "Test message"


def test_factpack_get_invoice_ids():
    """Test getting all invoice IDs from FactPack."""
    fp = FactPack()

    # Add invoice from session context
    from datetime import datetime
    from app.db.models import generate_uuid

    session_ctx = SessionContext(
        id=generate_uuid(),
        tenant_id="tenant-123",
        last_selected_invoice_id="145",
        last_selected_customer_id=None,
        last_invoice_list_json=None,
        last_artifact_type=None,
        updated_at=datetime.utcnow(),
        created_at=datetime.utcnow(),
    )
    fp.add_session_context(session_ctx, [])

    # Add invoice list
    fp.add_invoice_list([{"qbo_invoice_id": "146"}, {"qbo_invoice_id": "147"}])

    # Add invoice detail
    fp.add_invoice_detail({"qbo_invoice_id": "148"})

    ids = fp.get_invoice_ids()

    assert "145" in ids
    assert "146" in ids
    assert "147" in ids
    assert "148" in ids
    assert len(ids) == 4


def test_factpack_get_invoice_amounts():
    """Test getting invoice amounts from FactPack."""
    fp = FactPack()

    fp.add_invoice_list([{"qbo_invoice_id": "145", "balance": 2450.0}, {"qbo_invoice_id": "146", "balance": 1200.5}])

    amounts = fp.get_invoice_amounts()

    assert amounts["145"] == 2450.0
    assert amounts["146"] == 1200.5


def test_factpack_get_invoice_days_overdue():
    """Test getting days overdue from FactPack."""
    fp = FactPack()

    fp.add_invoice_detail({"qbo_invoice_id": "145", "days_past_due": 15})

    days = fp.get_invoice_days_overdue()

    assert days["145"] == 15
