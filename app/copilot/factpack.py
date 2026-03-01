"""FactPack builder for grounding LLM responses."""

import json
from datetime import date
from typing import Any, Optional

from app.db.models import SessionContext


class FactPack:
    """
    Container for all factual data used to ground LLM responses.

    The FactPack ensures that LLM-generated content is based only on
    verified facts from the database and business rules.
    """

    def __init__(self):
        """Initialize empty FactPack."""
        self.session_context: Optional[dict[str, Any]] = None
        self.user_message: Optional[str] = None
        self.intent: Optional[str] = None
        self.tool_results: dict[str, Any] = {}
        self.business_rules: dict[str, Any] = {}
        self.today: date = date.today()

    def add_session_context(
        self,
        session_ctx: SessionContext,
        last_invoice_list: Optional[list[str]] = None,
    ) -> None:
        """
        Add session context to FactPack.

        Args:
            session_ctx: SessionContext database model
            last_invoice_list: Parsed invoice list from JSON
        """
        self.session_context = {
            "session_id": session_ctx.id,
            "last_selected_invoice_id": session_ctx.last_selected_invoice_id,
            "last_selected_customer_id": session_ctx.last_selected_customer_id,
            "last_invoice_list": last_invoice_list or [],
            "last_artifact_type": session_ctx.last_artifact_type,
        }

    def add_user_message(self, message: str) -> None:
        """Add user message to FactPack."""
        self.user_message = message

    def add_intent(self, intent: str) -> None:
        """Add parsed intent to FactPack."""
        self.intent = intent

    def add_invoice_list(self, invoices: list[dict[str, Any]]) -> None:
        """
        Add invoice list to tool results.

        Args:
            invoices: List of invoice dicts with scoring
        """
        self.tool_results["invoice_list"] = invoices

    def add_invoice_detail(self, invoice: dict[str, Any]) -> None:
        """
        Add invoice detail to tool results.

        Args:
            invoice: Invoice detail dict
        """
        self.tool_results["invoice_detail"] = invoice

    def add_customer_detail(self, customer: dict[str, Any]) -> None:
        """
        Add customer detail to tool results.

        Args:
            customer: Customer detail dict
        """
        self.tool_results["customer_detail"] = customer

    def add_business_rule(self, key: str, value: Any) -> None:
        """
        Add business rule or policy to FactPack.

        Args:
            key: Rule identifier
            value: Rule value (string, dict, etc.)
        """
        self.business_rules[key] = value

    def to_dict(self) -> dict[str, Any]:
        """
        Convert FactPack to dictionary for LLM prompt.

        Returns:
            Dict with all facts organized by category
        """
        return {
            "today": self.today.isoformat(),
            "user_message": self.user_message,
            "intent": self.intent,
            "session_context": self.session_context,
            "tool_results": self.tool_results,
            "business_rules": self.business_rules,
        }

    def to_json(self) -> str:
        """
        Convert FactPack to JSON string for LLM prompt.

        Returns:
            JSON string with all facts
        """
        return json.dumps(self.to_dict(), indent=2, default=str)

    def get_invoice_ids(self) -> set[str]:
        """
        Get all invoice IDs present in FactPack.

        Used for validation to ensure LLM doesn't invent invoice IDs.

        Returns:
            Set of invoice IDs from all sources
        """
        ids = set()

        # From selected invoice
        if self.session_context and self.session_context.get("last_selected_invoice_id"):
            ids.add(self.session_context["last_selected_invoice_id"])

        # From invoice list
        if "invoice_list" in self.tool_results:
            for inv in self.tool_results["invoice_list"]:
                if "qbo_invoice_id" in inv:
                    ids.add(inv["qbo_invoice_id"])

        # From invoice detail
        if "invoice_detail" in self.tool_results:
            if "qbo_invoice_id" in self.tool_results["invoice_detail"]:
                ids.add(self.tool_results["invoice_detail"]["qbo_invoice_id"])

        return ids

    def get_invoice_amounts(self) -> dict[str, float]:
        """
        Get all invoice amounts from FactPack.

        Used for validation to ensure LLM doesn't invent amounts.

        Returns:
            Dict mapping invoice_id -> balance
        """
        amounts = {}

        # From invoice list
        if "invoice_list" in self.tool_results:
            for inv in self.tool_results["invoice_list"]:
                if "qbo_invoice_id" in inv and "balance" in inv:
                    amounts[inv["qbo_invoice_id"]] = float(inv["balance"])

        # From invoice detail
        if "invoice_detail" in self.tool_results:
            detail = self.tool_results["invoice_detail"]
            if "qbo_invoice_id" in detail and "balance" in detail:
                amounts[detail["qbo_invoice_id"]] = float(detail["balance"])

        return amounts

    def get_invoice_days_overdue(self) -> dict[str, int]:
        """
        Get days overdue for all invoices in FactPack.

        Used for validation.

        Returns:
            Dict mapping invoice_id -> days_overdue
        """
        days = {}

        # From invoice list
        if "invoice_list" in self.tool_results:
            for inv in self.tool_results["invoice_list"]:
                if "qbo_invoice_id" in inv and "days_past_due" in inv:
                    days[inv["qbo_invoice_id"]] = int(inv["days_past_due"])

        # From invoice detail
        if "invoice_detail" in self.tool_results:
            detail = self.tool_results["invoice_detail"]
            if "qbo_invoice_id" in detail and "days_past_due" in detail:
                days[detail["qbo_invoice_id"]] = int(detail["days_past_due"])

        return days
