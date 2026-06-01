"""MiniMax provider — uses Anthropic Messages API format with X-Api-Key auth.

MiniMax provides an Anthropic-compatible endpoint:
  https://api.minimaxi.com/anthropic

Key difference from standard Anthropic: MiniMax requires the auth header
to be named 'X-Api-Key' (not the SDK default 'x-api-key').
"""
from typing import Optional, List, Dict, Any
from anthropic import AsyncAnthropic
from schemas.llm import LLMResponse
from .anthropic import AnthropicProvider


class MiniMaxProvider(AnthropicProvider):
    """Calls MiniMax via Anthropic Messages API with X-Api-Key auth header."""

    def _get_client(
        self, api_key: str, base_url: str, timeout_ms: int
    ) -> AsyncAnthropic:
        """Create client with X-Api-Key header required by MiniMax."""
        key = f"{api_key}:{base_url}"
        if key not in self._clients:
            self._clients[key] = AsyncAnthropic(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout_ms / 1000,
                default_headers={"X-Api-Key": api_key},
            )
        return self._clients[key]

    async def chat_completion(
        self,
        model: str,
        messages: List,
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
        timeout_ms: int,
        config: Dict[str, Any],
    ) -> LLMResponse:
        """Standard Anthropic Messages API call via MiniMax endpoint."""
        mm_config = dict(config)
        if not mm_config.get("base_url"):
            mm_config["base_url"] = "https://api.minimaxi.com/anthropic"

        return await super().chat_completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            timeout_ms=timeout_ms,
            config=mm_config,
        )
