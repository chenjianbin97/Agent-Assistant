"""DeepSeek provider — uses Anthropic Messages API format.

DeepSeek officially supports an Anthropic-compatible endpoint:
  https://api.deepseek.com/anthropic/v1/messages
  Docs: https://api-docs.deepseek.com/zh-cn/guides/anthropic_api

This avoids the DSML text-format tool call leakage that plagues the
OpenAI-compatible endpoint (GitHub Issue #1244).
"""
from typing import Optional, List, Dict, Any
from schemas.llm import LLMResponse, ToolCall
from .anthropic import AnthropicProvider
from core.logging import log


class DeepSeekProvider(AnthropicProvider):
    """Uses Anthropic Messages API format to call DeepSeek.

    Inherits all AnthropicProvider behaviour:
    - AgentMessage → Anthropic message conversion
    - Tool conversion (OpenAI → Anthropic format)
    - Response parsing (text/thinking/tool_use → LLMResponse)
    - Error classification

    The Anthropic endpoint's tool calling is more reliable than the
    OpenAI-compatible endpoint which leaks DSML markup into content.
    """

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
        """Standard Anthropic Messages API call via DeepSeek endpoint."""
        # Default base_url to DeepSeek's Anthropic endpoint
        ds_config = dict(config)
        if not ds_config.get("base_url"):
            ds_config["base_url"] = "https://api.deepseek.com/anthropic"

        return await super().chat_completion(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            timeout_ms=timeout_ms,
            config=ds_config,
        )
