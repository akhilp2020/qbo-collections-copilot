"""LLM Provider interface for router and composer."""

from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    """
    Abstract interface for LLM providers.

    Providers must implement two methods:
    1. generate_router_output: Parse user message into intent and parameters
    2. generate_composer_output: Generate natural language response and artifacts
    """

    @abstractmethod
    def generate_router_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Generate router output from user message.

        Args:
            messages: List of message dicts with 'role' and 'content'
            schema: JSON schema for router output validation

        Returns:
            Dict matching RouterOutput schema
        """
        pass

    @abstractmethod
    def generate_composer_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Generate composer output from fact pack.

        Args:
            messages: List of message dicts with 'role' and 'content'
            schema: JSON schema for composer output validation

        Returns:
            Dict matching ComposerOutput schema
        """
        pass
