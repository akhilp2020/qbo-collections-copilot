"""Unit tests for copilot intent router."""
import pytest

from app.copilot.router import Intent, parse_days_threshold, parse_invoice_id, parse_list_position, route_intent


class TestParseHelpers:
    """Test helper parsing functions."""

    def test_parse_days_threshold_patterns(self):
        """Test various days threshold patterns."""
        assert parse_days_threshold("more than 5 days") == 5
        assert parse_days_threshold("overdue > 10 days") == 10
        assert parse_days_threshold("overdue 7 days") == 7
        assert parse_days_threshold("15+ days overdue") == 15
        assert parse_days_threshold("Show invoices > 30 days") == 30

    def test_parse_days_threshold_not_found(self):
        """Test when no days threshold found."""
        assert parse_days_threshold("show overdue invoices") is None
        assert parse_days_threshold("top ar") is None

    def test_parse_list_position(self):
        """Test list position parsing."""
        assert parse_list_position("open the first one") == 1
        assert parse_list_position("show second") == 2
        assert parse_list_position("open the third") == 3
        assert parse_list_position("1st invoice") == 1
        assert parse_list_position("show 2nd") == 2
        assert parse_list_position("the 3rd one") == 3
        assert parse_list_position("fourth") == 4
        assert parse_list_position("5th") == 5

    def test_parse_list_position_not_found(self):
        """Test when no position found."""
        assert parse_list_position("open invoice 1032") is None
        assert parse_list_position("show ar") is None

    def test_parse_invoice_id(self):
        """Test invoice ID extraction."""
        assert parse_invoice_id("open invoice 1032") == "1032"
        assert parse_invoice_id("show 1045") == "1045"
        assert parse_invoice_id("invoice 9876") == "9876"
        assert parse_invoice_id("open 5432") == "5432"
        # Standalone 4-digit number
        assert parse_invoice_id("show details for 1111") == "1111"

    def test_parse_invoice_id_not_found(self):
        """Test when no invoice ID found."""
        assert parse_invoice_id("top ar") is None
        assert parse_invoice_id("show overdue") is None


class TestIntentRouting:
    """Test intent routing logic."""

    def test_top_ar_to_chase_variants(self):
        """Test TOP_AR_TO_CHASE intent detection."""
        messages = [
            "What AR should I chase today?",
            "top ar to chase",
            "highest value invoices",
            "what should I collect today",
            "show top invoices",
            "priority accounts",
        ]

        for msg in messages:
            parsed = route_intent(msg)
            assert parsed.intent == Intent.TOP_AR_TO_CHASE, f"Failed for: {msg}"

    def test_overdue_invoices_variants(self):
        """Test OVERDUE_INVOICES intent detection."""
        # Without threshold
        parsed = route_intent("show overdue invoices")
        assert parsed.intent == Intent.OVERDUE_INVOICES
        assert parsed.days_threshold == 5  # default

        # With threshold
        parsed = route_intent("overdue more than 10 days")
        assert parsed.intent == Intent.OVERDUE_INVOICES
        assert parsed.days_threshold == 10

        parsed = route_intent("show invoices > 30 days")
        assert parsed.intent == Intent.OVERDUE_INVOICES
        assert parsed.days_threshold == 30

        parsed = route_intent("pending invoices")
        assert parsed.intent == Intent.OVERDUE_INVOICES

        parsed = route_intent("past due items")
        assert parsed.intent == Intent.OVERDUE_INVOICES

    def test_open_invoice_with_id(self):
        """Test OPEN_INVOICE intent with explicit ID."""
        parsed = route_intent("open invoice 1032")
        assert parsed.intent == Intent.OPEN_INVOICE
        assert parsed.invoice_id == "1032"
        assert parsed.list_position is None

    def test_open_invoice_with_position(self):
        """Test OPEN_INVOICE intent with list position."""
        parsed = route_intent("open the second one")
        assert parsed.intent == Intent.OPEN_INVOICE
        assert parsed.list_position == 2
        assert parsed.invoice_id is None

        parsed = route_intent("show first invoice")
        assert parsed.intent == Intent.OPEN_INVOICE
        assert parsed.list_position == 1

        parsed = route_intent("view the third")
        assert parsed.intent == Intent.OPEN_INVOICE
        assert parsed.list_position == 3

    def test_open_invoice_variants(self):
        """Test OPEN_INVOICE intent detection variants."""
        messages = [
            "open invoice 1045",
            "show invoice 9876",
            "view invoice details for 1234",
            "invoice details 5555",
        ]

        for msg in messages:
            parsed = route_intent(msg)
            assert parsed.intent == Intent.OPEN_INVOICE, f"Failed for: {msg}"
            assert parsed.invoice_id is not None

    def test_draft_email_variants(self):
        """Test DRAFT_EMAIL intent detection."""
        messages = [
            "draft email",
            "draft reminder email",
            "write email for this invoice",
            "draft a reminder",
        ]

        for msg in messages:
            parsed = route_intent(msg)
            assert parsed.intent == Intent.DRAFT_EMAIL, f"Failed for: {msg}"

    def test_draft_email_with_invoice_id(self):
        """Test DRAFT_EMAIL with explicit invoice ID."""
        parsed = route_intent("draft email for invoice 1032")
        assert parsed.intent == Intent.DRAFT_EMAIL
        assert parsed.invoice_id == "1032"

    def test_show_pdf_variants(self):
        """Test SHOW_PDF intent detection."""
        messages = [
            "show pdf",
            "download pdf",
            "invoice pdf",
            "show the pdf for this invoice",
        ]

        for msg in messages:
            parsed = route_intent(msg)
            assert parsed.intent == Intent.SHOW_PDF, f"Failed for: {msg}"

    def test_show_pdf_with_invoice_id(self):
        """Test SHOW_PDF with explicit invoice ID."""
        parsed = route_intent("show pdf for invoice 1032")
        assert parsed.intent == Intent.SHOW_PDF
        assert parsed.invoice_id == "1032"

    def test_help_fallback(self):
        """Test HELP intent fallback."""
        messages = [
            "hello",
            "help",
            "what can you do",
            "random gibberish",
            "",
        ]

        for msg in messages:
            parsed = route_intent(msg)
            assert parsed.intent == Intent.HELP, f"Failed for: {msg}"

    def test_case_insensitive(self):
        """Test that routing is case insensitive."""
        messages = [
            ("TOP AR TO CHASE", Intent.TOP_AR_TO_CHASE),
            ("OPEN INVOICE 1032", Intent.OPEN_INVOICE),
            ("Draft Email", Intent.DRAFT_EMAIL),
            ("SHOW PDF", Intent.SHOW_PDF),
        ]

        for msg, expected_intent in messages:
            parsed = route_intent(msg)
            assert parsed.intent == expected_intent, f"Failed for: {msg}"

    def test_ambiguous_keywords_prioritization(self):
        """Test that more specific intents take precedence."""
        # "overdue" in context of opening invoice should route to OPEN_INVOICE
        # if "open" is present
        parsed = route_intent("open the most overdue invoice")
        # This is ambiguous but should parse as OPEN_INVOICE since "open" is present
        assert parsed.intent == Intent.OPEN_INVOICE

        # Pure "overdue" without open/show should route to OVERDUE_INVOICES
        parsed = route_intent("show me overdue items")
        assert parsed.intent == Intent.OVERDUE_INVOICES
