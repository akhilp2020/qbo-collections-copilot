"""Noop LLM provider that returns deterministic outputs."""

from typing import Any

from app.llm.provider import LLMProvider


class NoopProvider(LLMProvider):
    """
    No-op provider that returns deterministic router/composer outputs.

    Used when LLM_PROVIDER=none or when OpenAI key is not configured.
    Falls back to keyword-based routing and template-based composition.
    """

    def generate_router_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Return a HELP intent for all messages.

        The actual deterministic routing logic is handled by the fallback
        in router_llm.py, so this just returns UNKNOWN to trigger fallback.
        """
        return {
            "intent": "UNKNOWN",
            "params": {},
            "artifact_request": "none",
        }

    def generate_composer_output(
        self, messages: list[dict[str, str]], schema: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Return a basic message indicating LLM is disabled.

        The actual composition is handled by fallback logic in composer_llm.py.
        """
        return {
            "assistant_message": "LLM provider is disabled. Using deterministic responses.",
            "chat_items": [],
            "artifact": {"type": "none"},
            "suggested_prompts": [],
        }
