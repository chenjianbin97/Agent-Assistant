"""Base classes and error types for LLM providers."""
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from schemas.llm import AgentMessage, LLMResponse


class ProviderError(Exception):
    """Retryable provider error (timeout, 5xx, 429, connection failure)."""


class FatalProviderError(Exception):
    """Non-retryable provider error (4xx auth/param errors)."""


class BaseLLMProvider(ABC):
    """Abstract interface for LLM providers.

    Each provider handles format conversion internally:
    AgentMessage → provider-native format → LLMResponse.
    """

    @abstractmethod
    async def chat_completion(
        self,
        model: str,
        messages: List[AgentMessage],
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
        timeout_ms: int,
        config: Dict[str, Any],
    ) -> LLMResponse:
        """Send chat completion to this provider.

        Args:
            model: Provider-specific model ID.
            messages: Provider-agnostic AgentMessage list.
            temperature: Sampling temperature (0.0–1.0).
            max_tokens: Max output tokens, or None for provider default.
            tools: OpenAI-format tool schemas, or None.
            timeout_ms: Per-request timeout in milliseconds.
            config: Provider-specific config (api_key, base_url, etc.).
        """
        ...

    @abstractmethod
    def is_available(self, config: Dict[str, Any]) -> bool:
        """Check if this provider is usable with given config."""
        ...
