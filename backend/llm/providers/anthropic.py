"""Anthropic native API provider."""
import time
from typing import Optional, List, Dict, Any
import anthropic
from anthropic import AsyncAnthropic
from core.logging import log
from core.tracing import span
from schemas.llm import AgentMessage, LLMResponse, ToolCall, MessageRole
from .base import BaseLLMProvider, ProviderError, FatalProviderError


class AnthropicProvider(BaseLLMProvider):
    """Provider for Anthropic's native Messages API."""

    def __init__(self):
        self._clients: Dict[str, AsyncAnthropic] = {}

    def _get_client(self, api_key: str, base_url: str, timeout_ms: int) -> AsyncAnthropic:
        key = f"{api_key}:{base_url}"
        if key not in self._clients:
            self._clients[key] = AsyncAnthropic(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout_ms / 1000,
            )
        return self._clients[key]

    def is_available(self, config: Dict[str, Any]) -> bool:
        return bool(config.get("api_key"))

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
        api_key = config.get("api_key", "")
        base_url = config.get("base_url", "")
        default_max_tokens = config.get("max_tokens", 4096)

        if not api_key:
            raise FatalProviderError("AnthropicProvider: api_key missing")

        client = self._get_client(api_key, base_url, timeout_ms)
        start_time = time.time()

        system_text, anthropic_messages = self._agent_messages_to_anthropic(messages)
        anthropic_tools = self._convert_tools_to_anthropic(tools)

        kwargs: Dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens or default_max_tokens,
            "messages": anthropic_messages,
            "temperature": temperature,
        }
        if system_text:
            kwargs["system"] = system_text
        if anthropic_tools:
            kwargs["tools"] = anthropic_tools
            kwargs["tool_choice"] = {"type": "auto"}

        try:
            async with span("llm.anthropic", {"model": model}):
                log.info(
                    f"[Anthropic] model={model}, "
                    f"messages={len(anthropic_messages)}, "
                    f"tools={len(anthropic_tools or [])}"
                )
                # Debug: log content structure of first user message
                if anthropic_messages:
                    first = anthropic_messages[0]
                    content = first.get("content", "")
                    if isinstance(content, list):
                        types = [b.get("type", "?") for b in content]
                        log.info(f"[Anthropic] first message content types: {types}")
                    else:
                        log.info(f"[Anthropic] first message content type: text ({len(str(content))} chars)")
                response = await client.messages.create(**kwargs)

                duration = int((time.time() - start_time) * 1000)
                result = self._response_to_llm_response(response)
                result.duration_ms = duration
                log.info(
                    f"[Anthropic] response: stop_reason={response.stop_reason}, "
                    f"input_tokens={response.usage.input_tokens}, "
                    f"output_tokens={response.usage.output_tokens}"
                )
                return result

        except anthropic.RateLimitError as e:
            log.warning(f"[Anthropic] rate limit: {e}")
            raise ProviderError(f"rate limit: {e}")
        except anthropic.APIStatusError as e:
            if 400 <= e.status_code < 500 and e.status_code not in (408, 429):
                log.error(f"[Anthropic] fatal HTTP {e.status_code}: {e}")
                raise FatalProviderError(f"HTTP {e.status_code}: {e}")
            log.warning(f"[Anthropic] retryable HTTP {e.status_code}: {e}")
            raise ProviderError(f"HTTP {e.status_code}: {e}")
        except anthropic.APIError as e:
            log.warning(f"[Anthropic] API error: {e}")
            raise ProviderError(str(e))
        except Exception as e:
            log.error(f"[Anthropic] unexpected error: {e}")
            raise ProviderError(str(e))

    # ------------------------------------------------------------------
    # Message conversion
    # ------------------------------------------------------------------

    @staticmethod
    def _agent_messages_to_anthropic(
        messages: List[AgentMessage]
    ) -> tuple[Optional[str], List[Dict[str, Any]]]:
        system_parts: List[str] = []
        anthropic_messages: List[Dict[str, Any]] = []

        for msg in messages:
            if msg.role == MessageRole.SYSTEM:
                system_parts.append(msg.content)
                continue

            d = AnthropicProvider._single_message_to_anthropic(msg)
            if d is None:
                continue

            if anthropic_messages and anthropic_messages[-1]["role"] == d["role"]:
                prev = anthropic_messages[-1]
                prev_content = prev.get("content", "")
                curr_content = d.get("content", "")
                if isinstance(prev_content, str) and isinstance(curr_content, str):
                    prev["content"] = f"{prev_content}\n\n{curr_content}".strip()
                else:
                    blocks: List[Dict[str, Any]] = []
                    if isinstance(prev_content, str):
                        if prev_content:
                            blocks.append({"type": "text", "text": prev_content})
                    else:
                        blocks.extend(prev_content)
                    if isinstance(curr_content, str):
                        if curr_content:
                            blocks.append({"type": "text", "text": curr_content})
                    else:
                        blocks.extend(curr_content)
                    prev["content"] = blocks
            else:
                anthropic_messages.append(d)

        system_text = "\n\n".join(system_parts) if system_parts else None

        if not anthropic_messages:
            anthropic_messages.append({"role": "user", "content": "..."})
        elif anthropic_messages[0].get("role") == "assistant":
            anthropic_messages.insert(0, {"role": "user", "content": "..."})

        return system_text, anthropic_messages

    @staticmethod
    def _single_message_to_anthropic(msg: AgentMessage) -> Optional[Dict[str, Any]]:
        if msg.role == MessageRole.SYSTEM:
            return None
        if msg.role == MessageRole.TOOL:
            result: Dict[str, Any] = {
                "type": "tool_result",
                "tool_use_id": msg.tool_call_id or "",
                "content": msg.content or "",
            }
            if msg.is_error:
                result["is_error"] = True
            return {"role": "user", "content": [result]}
        if msg.role == MessageRole.ASSISTANT:
            content_blocks: List[Dict[str, Any]] = []
            if msg.content:
                content_blocks.append({"type": "text", "text": msg.content})
            for tc in msg.tool_calls:
                content_blocks.append({
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.name,
                    "input": tc.arguments,
                })
            return {"role": "assistant", "content": content_blocks}
        # USER role — support images (vision)
        if msg.role == MessageRole.USER and msg.images:
            content_blocks = []
            for img in msg.images:
                content_blocks.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": img.media_type,
                        "data": img.base64,
                    },
                })
            if msg.content:
                content_blocks.append({"type": "text", "text": msg.content})
            return {"role": "user", "content": content_blocks}
        return {"role": "user", "content": msg.content or ""}

    # ------------------------------------------------------------------
    # Tool conversion
    # ------------------------------------------------------------------

    @staticmethod
    def _convert_tools_to_anthropic(
        tools: Optional[List[Dict[str, Any]]]
    ) -> Optional[List[Dict[str, Any]]]:
        if not tools:
            return None
        result = []
        for tool in tools:
            tool_type = tool.get("type", "function")
            if tool_type == "function":
                func = tool.get("function", {})
                result.append({
                    "name": func.get("name", ""),
                    "description": func.get("description", ""),
                    "input_schema": func.get("parameters", {}),
                })
            elif "input_schema" in tool:
                result.append(tool)
        return result if result else None

    # ------------------------------------------------------------------
    # Response parsing
    # ------------------------------------------------------------------

    @staticmethod
    def _response_to_llm_response(response: Any) -> LLMResponse:
        content = ""
        thinking = ""
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content += block.text
            elif block.type == "thinking":
                thinking += getattr(block, "thinking", "")
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input if isinstance(block.input, dict) else {},
                ))

        return LLMResponse(
            content=content,
            reasoning=thinking or None,
            tool_calls=tool_calls,
            model=response.model,
            usage={
                "prompt_tokens": response.usage.input_tokens,
                "completion_tokens": response.usage.output_tokens,
                "total_tokens": response.usage.input_tokens + response.usage.output_tokens,
            },
        )
