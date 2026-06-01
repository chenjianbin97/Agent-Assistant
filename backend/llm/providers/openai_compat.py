"""OpenAI-compatible provider (SiliconFlow, DeepSeek, MiniMax, etc.)."""
import asyncio
import json
import re
import time
from typing import Optional, List, Dict, Any
from openai import AsyncOpenAI
from core.logging import log
from core.tracing import span
from schemas.llm import AgentMessage, LLMResponse, ToolCall
from .base import BaseLLMProvider, ProviderError, FatalProviderError


class OpenAICompatProvider(BaseLLMProvider):
    """Provider for any OpenAI-compatible API.

    Stateless — config (api_key, base_url) comes per-call from ChainStep.
    """

    def __init__(self):
        self._clients: Dict[str, AsyncOpenAI] = {}

    def _get_client(self, api_key: str, base_url: str, timeout_ms: int) -> AsyncOpenAI:
        key = f"{api_key}:{base_url}"
        if key not in self._clients:
            self._clients[key] = AsyncOpenAI(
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
        if not api_key:
            raise FatalProviderError("OpenAICompatProvider: api_key missing")

        client = self._get_client(api_key, base_url, timeout_ms)
        openai_messages = self._agent_messages_to_openai(messages)
        start_time = time.time()

        try:
            async with asyncio.timeout(timeout_ms / 1000):
                async with span("llm.openai_compat", {"model": model}):
                    kwargs = {
                        "model": model,
                        "messages": openai_messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                    if tools:
                        kwargs["tools"] = tools
                        kwargs["tool_choice"] = "auto"
                        # Force DeepSeek V4 to use structured tool_calls, not text
                        strict = config.get("strict_tool_mode", "")
                        if strict and strict not in ("false", "0", ""):
                            kwargs["strict_tool_mode"] = True

                    response = await client.chat.completions.create(**kwargs)
                    duration = int((time.time() - start_time) * 1000)
                    message = response.choices[0].message

                    result = LLMResponse(
                        content=message.content or "",
                        model=response.model,
                        usage={
                            "prompt_tokens": response.usage.prompt_tokens,
                            "completion_tokens": response.usage.completion_tokens,
                            "total_tokens": response.usage.total_tokens,
                        } if response.usage else {},
                        duration_ms=duration,
                    )

                    if message.tool_calls:
                        result.tool_calls = [
                            ToolCall(
                                id=tc.id,
                                name=tc.function.name,
                                arguments=self._parse_tool_args(tc.function.arguments),
                            )
                            for tc in message.tool_calls
                        ]
                    else:
                        dsml_calls = self._parse_deepseek_dsml(result.content)
                        if dsml_calls:
                            result.tool_calls = dsml_calls

                    return result

        except asyncio.TimeoutError:
            log.warning(f"[OpenAICompat] timeout ({timeout_ms}ms) for {model}")
            raise ProviderError(f"timeout after {timeout_ms}ms")
        except Exception as e:
            status = getattr(e, 'status_code', None) or getattr(
                getattr(e, 'response', None), 'status_code', None
            )
            if status and 400 <= status < 500 and status not in (408, 429):
                log.error(f"[OpenAICompat] fatal HTTP {status}: {e}")
                raise FatalProviderError(f"HTTP {status}: {e}")
            log.warning(f"[OpenAICompat] retryable error for {model}: {e}")
            raise ProviderError(str(e))

    # ------------------------------------------------------------------
    # Message conversion (moved from AgentMessage)
    # ------------------------------------------------------------------

    @staticmethod
    def _agent_messages_to_openai(messages: List[AgentMessage]) -> List[Dict[str, Any]]:
        result: List[Dict[str, Any]] = []
        for msg in messages:
            d: Dict[str, Any] = {"role": msg.role.value}

            # USER message with images -> vision content array
            if msg.role.value == "user" and msg.images:
                content_blocks: List[Dict[str, Any]] = []
                for img in msg.images:
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{img.media_type};base64,{img.base64}",
                        },
                    })
                if msg.content:
                    content_blocks.append({"type": "text", "text": msg.content})
                d["content"] = content_blocks
            else:
                d["content"] = msg.content or ""

            if msg.role.value == "assistant":
                if msg.tool_calls:
                    d["tool_calls"] = [tc.to_openai_dict() for tc in msg.tool_calls]
                # DeepSeek thinking mode: must pass reasoning_content back
                if msg.reasoning:
                    d["reasoning_content"] = msg.reasoning
            elif msg.role.value == "tool":
                d["tool_call_id"] = msg.tool_call_id or ""
            result.append(d)
        return result

    # ------------------------------------------------------------------
    # Tool arg parsing + DSML (moved from LLMService)
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_tool_args(raw: Any) -> Dict[str, Any]:
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str):
            try:
                return json.loads(raw)
            except Exception:
                return {"raw": raw}
        return {}

    @staticmethod
    def _parse_deepseek_dsml(content: str) -> Optional[List[ToolCall]]:
        if not content:
            return None
        pattern = r'<｜DSML｜function_calls>(.*?)</｜DSML｜function_calls>'
        match = re.search(pattern, content, re.DOTALL)
        if not match:
            return None
        calls = []
        invoke_pattern = r'<｜DSML｜invoke name="([^"]+)"[^>]*>(.*?)</｜DSML｜/invoke>'
        param_pattern = r'<｜DSML｜parameter name="([^"]+)"[^>]*>(.*?)</｜DSML｜/parameter>'
        for invoke_match in re.finditer(invoke_pattern, match.group(1), re.DOTALL):
            func_name = invoke_match.group(1)
            func_body = invoke_match.group(2)
            arguments = {}
            for param_match in re.finditer(param_pattern, func_body, re.DOTALL):
                param_name = param_match.group(1)
                param_value = param_match.group(2)
                arguments[param_name] = param_value
            calls.append(ToolCall(
                id=f"call_{len(calls)}",
                name=func_name,
                arguments=arguments,
            ))
        return calls if calls else None
