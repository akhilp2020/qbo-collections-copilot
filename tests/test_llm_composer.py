"""Unit tests for LLM composer and validation."""

import pytest
from unittest.mock import MagicMock

from app.copilot.composer_llm import compose_with_llm, get_default_composer_prompt
from app.copilot.factpack import FactPack
from app.copilot.validate import validate_composer_output, validate_router_output
from app.llm.noop import NoopProvider
from app.llm.schemas import ArtifactType, ChatItem, ComposerOutput


def test_composer_prompt_not_empty():
    """Test that default composer prompt is not empty."""
    prompt = get_default_composer_prompt()
    assert len(prompt) > 100
    assert "FactPack" in prompt
    assert "GROUNDING" in prompt


def test_compose_with_noop_provider():
    """Test composition with noop provider."""
    provider = NoopProvider()
    prompt = get_default_composer_prompt()

    # Build simple FactPack
    factpack = FactPack()
    factpack.add_user_message("What AR should I chase?")
    factpack.add_intent("TOP_AR_TO_CHASE")

    result = compose_with_llm(factpack, prompt, provider)

    assert isinstance(result, ComposerOutput)
    assert isinstance(result.assistant_message, str)
    assert len(result.assistant_message) > 0


def test_compose_with_mock_llm_provider():
    """Test composition with mocked LLM provider."""
    # Create mock provider
    mock_provider = MagicMock()
    mock_provider.generate_composer_output.return_value = {
        "assistant_message": "Here are your top invoices to chase today.",
        "chat_items": [
            {
                "id": "145",
                "title": "Invoice 1032 - Acme Corp",
                "subtitle": "$2,450.00 • 15 days overdue",
                "details": {"priority": 85},
            }
        ],
        "artifact": {"type": "none"},
        "suggested_prompts": ["Open the first invoice", "Draft email"],
    }

    prompt = get_default_composer_prompt()

    factpack = FactPack()
    factpack.add_user_message("What AR should I chase?")
    factpack.add_intent("TOP_AR_TO_CHASE")
    factpack.add_invoice_list(
        [
            {
                "qbo_invoice_id": "145",
                "doc_number": "1032",
                "customer_name": "Acme Corp",
                "balance": 2450.00,
                "days_past_due": 15,
                "priority_score": 85,
            }
        ]
    )

    result = compose_with_llm(factpack, prompt, mock_provider)

    assert result.assistant_message == "Here are your top invoices to chase today."
    assert len(result.chat_items) == 1
    assert result.chat_items[0].id == "145"
    assert result.artifact.type == ArtifactType.NONE
    assert len(result.suggested_prompts) == 2


def test_validate_composer_removes_invalid_invoice_id():
    """Test that validation removes chat items with invalid invoice IDs."""
    # Create output with invented invoice ID
    output = ComposerOutput(
        assistant_message="Here are some invoices",
        chat_items=[
            ChatItem(id="145", title="Invoice 1032", subtitle="$100", details={}),
            ChatItem(id="999", title="Invoice 9999", subtitle="$200", details={}),  # Invalid
        ],
        artifact={"type": "none"},
    )

    # Build FactPack with only invoice 145
    factpack = FactPack()
    factpack.add_invoice_list([{"qbo_invoice_id": "145", "balance": 100.0}])

    validated = validate_composer_output(output, factpack)

    # Should keep only valid invoice
    assert len(validated.chat_items) == 1
    assert validated.chat_items[0].id == "145"


def test_validate_composer_clears_invalid_invoice_artifact():
    """Test that validation clears artifact with invalid invoice ID."""
    # Create output with invalid invoice in artifact
    output = ComposerOutput(
        assistant_message="Here's invoice 999",
        chat_items=[],
        artifact={
            "type": "invoice",
            "title": "Invoice 999",
            "payload": {"qbo_invoice_id": "999"},  # Invalid
        },
    )

    # Build FactPack with different invoice
    factpack = FactPack()
    factpack.add_invoice_detail({"qbo_invoice_id": "145", "doc_number": "1032", "balance": 100.0})

    validated = validate_composer_output(output, factpack)

    # Should clear artifact
    assert validated.artifact.type == ArtifactType.NONE
    assert "error" in validated.assistant_message.lower()


def test_validate_composer_accepts_valid_data():
    """Test that validation accepts valid data unchanged."""
    output = ComposerOutput(
        assistant_message="Here's invoice 1032",
        chat_items=[ChatItem(id="145", title="Invoice 1032", subtitle="$100", details={})],
        artifact={
            "type": "invoice",
            "title": "Invoice 1032",
            "payload": {"qbo_invoice_id": "145"},
        },
    )

    factpack = FactPack()
    factpack.add_invoice_detail({"qbo_invoice_id": "145", "doc_number": "1032", "balance": 100.0})

    validated = validate_composer_output(output, factpack)

    assert validated.assistant_message == output.assistant_message
    assert len(validated.chat_items) == 1
    assert validated.artifact.type == ArtifactType.INVOICE


def test_validate_composer_sanitizes_invalid_invoice_reference_in_message():
    """Test that message invoice references not in FactPack are redacted."""
    output = ComposerOutput(
        assistant_message="Please open invoice 9999 for review.",
        chat_items=[],
        artifact={"type": "none"},
    )

    factpack = FactPack()
    factpack.add_invoice_detail({"qbo_invoice_id": "145", "doc_number": "1032", "balance": 100.0})

    validated = validate_composer_output(output, factpack)

    assert "invoice 9999" not in validated.assistant_message.lower()
    assert "invoice [redacted]" in validated.assistant_message.lower()


def test_validate_composer_sanitizes_invalid_amount_in_message():
    """Test that amounts not present in FactPack are redacted."""
    output = ComposerOutput(
        assistant_message="Invoice 1032 has an outstanding balance of $999.00.",
        chat_items=[],
        artifact={"type": "none"},
    )

    factpack = FactPack()
    factpack.add_invoice_detail({"qbo_invoice_id": "145", "doc_number": "1032", "balance": 2450.0})

    validated = validate_composer_output(output, factpack)

    assert "$999.00" not in validated.assistant_message
    assert "$[redacted]" in validated.assistant_message


def test_validate_router_output_valid():
    """Test that valid router output passes validation."""
    valid_outputs = [
        {"intent": "TOP_AR_TO_CHASE", "params": {}, "artifact_request": "none"},
        {"intent": "OVERDUE_INVOICES", "params": {"min_days_overdue": 5}, "artifact_request": "none"},
        {"intent": "OPEN_INVOICE", "params": {"invoice_id": "145"}, "artifact_request": "invoice"},
    ]

    for output in valid_outputs:
        assert validate_router_output(output) is True


def test_validate_router_output_invalid():
    """Test that invalid router output fails validation."""
    invalid_outputs = [
        {"params": {}},  # Missing intent
        {"intent": "INVALID_INTENT", "params": {}},  # Invalid intent
        {"intent": "TOP_AR_TO_CHASE", "params": "not_a_dict"},  # Invalid params type
        {"intent": "TOP_AR_TO_CHASE", "params": {}, "artifact_request": "invalid_type"},  # Invalid artifact
    ]

    for output in invalid_outputs:
        assert validate_router_output(output) is False


def test_compose_with_llm_exception_returns_error():
    """Test that LLM exception returns error message."""
    # Create mock provider that raises exception
    mock_provider = MagicMock()
    mock_provider.generate_composer_output.side_effect = Exception("LLM error")

    prompt = get_default_composer_prompt()
    factpack = FactPack()

    result = compose_with_llm(factpack, prompt, mock_provider)

    assert "error" in result.assistant_message.lower()
    assert result.artifact.type == ArtifactType.NONE
