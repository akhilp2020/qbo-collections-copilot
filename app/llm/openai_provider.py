"""OpenAI LLM provider implementation."""

import json
import os
from typing import Any

try:
    from openai import OpenAI
except ModuleNotFoundError:  # pragma: no cover - exercised in environments without openai package
    class OpenAI:  # type: ignore[no-redef]
        """Fallback stub so tests can import/patch this module without openai installed."""

        def __init__(self, *args, **kwargs):
            raise ModuleNotFoundError("openai package is required for OpenAIProvider")

from app.llm.provider import LLMProvider


class OpenAIProvider(LLMProvider):
    """
    OpenAI-based LLM provider.

    Uses OpenAI's Chat Completions API with structured outputs (JSON mode).
    Configuration via environment variables:
    - OPENAI_API_KEY (required)
    - OPENAI_MODEL (default: gpt-4o-mini)
    - OPENAI_BASE_URL (optional, for Azure or proxies)
    """

    def __init__(self):
        """Initialize OpenAI client."""
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable is required")

        base_url = os.getenv("OPENAI_BASE_URL")
        self.model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

        # Initialize OpenAI client
        if base_url:
            self.client = OpenAI(api_key=api_key, base_url=base_url)
        else:
            self.client = OpenAI(api_key=api_key)

    def generate_router_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Generate router output using OpenAI.

        Args:
            messages: List of message dicts with 'role' and 'content'
            schema: JSON schema for router output validation

        Returns:
            Dict matching RouterOutput schema
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore
                response_format={"type": "json_object"},
                temperature=0.1,  # Low temperature for consistent routing
                max_tokens=300,
            )

            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty response from OpenAI")

            result = json.loads(content)
            return result

        except Exception as e:
            # If OpenAI call fails, return UNKNOWN to trigger fallback
            return {
                "intent": "UNKNOWN",
                "params": {},
                "artifact_request": "none",
            }

    def generate_composer_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Generate composer output using OpenAI.

        Args:
            messages: List of message dicts with 'role' and 'content'
            schema: JSON schema for composer output validation

        Returns:
            Dict matching ComposerOutput schema
        """
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,  # type: ignore
                response_format={"type": "json_object"},
                temperature=0.7,  # Higher temperature for more natural language
                max_tokens=2000,
            )

            content = response.choices[0].message.content
            if not content:
                raise ValueError("Empty response from OpenAI")

            result = json.loads(content)
            return result

        except Exception as e:
            # If OpenAI call fails, return basic fallback
            return {
                "assistant_message": f"I encountered an error processing your request: {str(e)}",
                "chat_items": [],
                "artifact": {"type": "none"},
                "suggested_prompts": [],
            }
