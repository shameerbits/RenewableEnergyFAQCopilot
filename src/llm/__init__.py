"""LLM integration: provider clients behind one generate(messages) interface (Task 8)."""

from .llm_client import ExtractiveClient, GroqClient, LLMResult

__all__ = ["ExtractiveClient", "GroqClient", "LLMResult"]
