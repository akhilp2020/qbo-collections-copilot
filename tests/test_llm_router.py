"""Unit tests for LLM router with fallback."""

import pytest
from unittest.mock import MagicMock

from app.copilot.router_llm import route_with_llm, get_default_router_prompt
from app.llm.noop import NoopProvider
from app.llm.schemas import Intent


def test_router_prompt_not_empty():
    """Test that default router prompt is not empty."""
    prompt = get_default_router_prompt()
    assert len(prompt) > 100
    assert "TOP_AR_TO_CHASE" in prompt
    assert "OVERDUE_INVOICES" in prompt


def test_route_with_noop_provider_falls_back():
    """Test that noop provider triggers deterministic fallback."""
    provider = NoopProvider()
    prompt = get_default_router_prompt()

    # Test various messages
    test_cases = [
        ("What AR should I chase today?", Intent.TOP_AR_TO_CHASE),
        ("Show invoices overdue more than 5 days", Intent.OVERDUE_INVOICES),
        ("Open invoice 1032", Intent.OPEN_INVOICE),
        ("Draft reminder email", Intent.DRAFT_EMAIL),
        ("Show PDF", Intent.SHOW_PDF),
        ("help me", Intent.HELP),
    ]

    for message, expected_intent in test_cases:
        result = route_with_llm(message, prompt, provider)
        assert result.intent == expected_intent


def test_route_extracts_days_threshold():
    """Test that router extracts days threshold from message."""
    provider = NoopProvider()
    prompt = get_default_router_prompt()

    result = route_with_llm("Show invoices overdue more than 10 days", prompt, provider)
    assert result.intent == Intent.OVERDUE_INVOICES
    assert result.params.min_days_overdue == 10


def test_route_extracts_invoice_id():
    """Test that router extracts invoice ID from message."""
    provider = NoopProvider()
    prompt = get_default_router_prompt()

    result = route_with_llm("Open invoice INV-1032", prompt, provider)
    assert result.intent == Intent.OPEN_INVOICE
    assert result.params.invoice_id == "INV-1032"


def test_route_extracts_ordinal():
    """Test that router extracts ordinal position from message."""
    provider = NoopProvider()
    prompt = get_default_router_prompt()

    test_cases = [
        ("Open the first one", 1),
        ("Show me the second invoice", 2),
        ("Open the third one", 3),
    ]

    for message, expected_ordinal in test_cases:
        result = route_with_llm(message, prompt, provider)
        assert result.intent == Intent.OPEN_INVOICE
        assert result.params.ordinal == expected_ordinal


def test_route_with_mock_llm_provider():
    """Test routing with mocked LLM provider."""
    # Create mock provider
    mock_provider = MagicMock()
    mock_provider.generate_router_output.return_value = {
        "intent": "OPEN_INVOICE",
        "params": {"invoice_id": "145", "ordinal": None, "min_days_overdue": None, "tone": None},
        "artifact_request": "invoice",
    }

    prompt = get_default_router_prompt()
    result = route_with_llm("Show me invoice 145", prompt, mock_provider)

    assert result.intent == Intent.OPEN_INVOICE
    assert result.params.invoice_id == "145"
    assert result.artifact_request.value == "invoice"

    # Verify LLM was called
    assert mock_provider.generate_router_output.called


def test_route_with_invalid_llm_output_falls_back():
    """Test that invalid LLM output triggers deterministic fallback."""
    # Create mock provider that returns invalid output
    mock_provider = MagicMock()
    mock_provider.generate_router_output.return_value = {
        "intent": "INVALID_INTENT",  # Invalid intent
        "params": {},
    }

    prompt = get_default_router_prompt()
    result = route_with_llm("What AR should I chase?", prompt, mock_provider)

    # Should fall back to deterministic routing
    assert result.intent == Intent.TOP_AR_TO_CHASE


def test_route_with_llm_exception_falls_back():
    """Test that LLM exception triggers deterministic fallback."""
    # Create mock provider that raises exception
    mock_provider = MagicMock()
    mock_provider.generate_router_output.side_effect = Exception("LLM error")

    prompt = get_default_router_prompt()
    result = route_with_llm("Show overdue invoices", prompt, mock_provider)

    # Should fall back to deterministic routing
    assert result.intent == Intent.OVERDUE_INVOICES
