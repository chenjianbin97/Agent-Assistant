# LLM Provider Chain — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor LLMService into a provider-agnostic architecture with linear chain fallback for reliability.

**Architecture:** Extract provider logic (OpenAI-compat + Anthropic) into separate classes implementing `BaseLLMProvider`. Introduce `ChainRunner` that iterates a statically-configured model chain on failure. `LLMService` becomes a thin facade composing the chain runner + provider registry.

**Tech Stack:** Python 3.10+, pytest + pytest-asyncio, AsyncOpenAI, AsyncAnthropic, pydantic-settings

---

### Task 1: Foundation — error types + BaseLLMProvider

**Files:**
- Create: `backend/services/llm/providers/__init__.py`
- Create: `backend/services/llm/providers/base.py`
- Modify: `backend/core/config.py`
- Create: `backend/tests/test_providers.py`

- [ ] **Step 1: Add `llm_chain` field to Settings**

In `backend/core/config.py`, add one field after the existing `llm_provider` line:

```python
# LLM Provider Chain: "provider:model:timeout_s" comma-separated
# Example: "anthropic:claude-sonnet-4-6:30,silicomflow:Qwen/Qwen2.5-7B-Instruct:15"
llm_chain: str = ""
```

- [ ] **Step 2: Create `providers/__init__.py`**

```python
"""LLM provider registry and factory functions."""
```

- [ ] **Step 3: Create `providers/base.py` with error types and abstract class**

```python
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
            messages: Provider-agnostic messages.
            config: Provider-specific config dict (api_key, base_url, etc.).
        """
        ...

    @abstractmethod
    def is_available(self, config: Dict[str, Any]) -> bool:
        """Check if this provider is usable with given config."""
        ...
```

- [ ] **Step 4: Write abstract class contract test**

In `backend/tests/test_providers.py`:

```python
"""Tests for LLM providers and chain runner."""
import pytest
from services.llm.providers.base import BaseLLMProvider, ProviderError, FatalProviderError


class TestBaseLLMProvider:
    def test_cannot_instantiate_abstract(self):
        with pytest.raises(TypeError):
            BaseLLMProvider()

    def test_concrete_must_implement_chat_completion(self):
        class Incomplete(BaseLLMProvider):
            def is_available(self, config):
                return True

        with pytest.raises(TypeError):
            Incomplete()

    def test_concrete_must_implement_is_available(self):
        class Incomplete(BaseLLMProvider):
            async def chat_completion(self, model, messages, temperature,
                                       max_tokens, tools, timeout_ms, config):
                pass

        with pytest.raises(TypeError):
            Incomplete()


class TestProviderError:
    def test_provider_error_is_retryable(self):
        err = ProviderError("timeout")
        assert str(err) == "timeout"
        assert isinstance(err, Exception)

    def test_fatal_provider_error_is_not_retryable(self):
        err = FatalProviderError("unauthorized")
        assert str(err) == "unauthorized"
        assert isinstance(err, Exception)
```

- [ ] **Step 5: Run tests to verify**

```bash
cd backend && python -m pytest tests/test_providers.py -v
```

Expected: 4 tests pass (2 abstract, 2 error type tests).

- [ ] **Step 6: Commit**

```bash
git add backend/core/config.py backend/services/llm/providers/ backend/tests/test_providers.py
git commit -m "feat: add BaseLLMProvider, error types, and llm_chain config field"
```

---

### Task 2: OpenAICompatProvider — extract from LLMService

**Files:**
- Create: `backend/services/llm/providers/openai_compat.py`
- Modify: `backend/schemas/llm.py` (remove `to_openai_dict` from AgentMessage, `from_openai_dict` from LLMResponse)
- Modify: `backend/tests/test_providers.py` (add conversion + DSML tests)

- [ ] **Step 1: Write failing tests for OpenAICompatProvider**

Append to `backend/tests/test_providers.py`:

```python
from services.llm.providers.openai_compat import OpenAICompatProvider
from schemas.llm import AgentMessage, LLMResponse, ToolCall, MessageRole


class TestOpenAICompatProvider:
    def test_message_conversion_simple(self):
        provider = OpenAICompatProvider()
        messages = [
            AgentMessage.system("Be helpful."),
            AgentMessage.user("Hello"),
        ]
        result = provider._agent_messages_to_openai(messages)
        assert result == [
            {"role": "system", "content": "Be helpful."},
            {"role": "user", "content": "Hello"},
        ]

    def test_message_conversion_with_tool_calls(self):
        provider = OpenAICompatProvider()
        messages = [
            AgentMessage.user("Search for cats"),
            AgentMessage.assistant(
                content="",
                tool_calls=[ToolCall(id="1", name="search", arguments={"q": "cats"})],
            ),
            AgentMessage.tool(
                content='{"results": ["cat.jpg"]}',
                tool_call_id="1",
                tool_name="search",
            ),
        ]
        result = provider._agent_messages_to_openai(messages)
        assert len(result) == 3
        assert result[1]["role"] == "assistant"
        assert result[1]["content"] == ""
        assert len(result[1]["tool_calls"]) == 1
        assert result[1]["tool_calls"][0]["function"]["name"] == "search"
        assert result[2]["role"] == "tool"
        assert result[2]["tool_call_id"] == "1"

    def test_parse_dsml_tool_calls(self):
        provider = OpenAICompatProvider()
        content = """Here are results.
<｜DSML｜function_calls>
<｜DSML｜invoke name="search">
<｜DSML｜parameter name="query">cats</｜DSML｜/parameter>
</｜DSML｜/invoke>
</｜DSML｜function_calls>"""
        calls = provider._parse_deepseek_dsml(content)
        assert calls is not None
        assert len(calls) == 1
        assert calls[0].name == "search"
        assert calls[0].arguments == {"query": "cats"}

    def test_parse_dsml_no_match(self):
        provider = OpenAICompatProvider()
        assert provider._parse_deepseek_dsml("No DSML here") is None
        assert provider._parse_deepseek_dsml("") is None

    def test_is_available_with_api_key(self):
        provider = OpenAICompatProvider()
        assert provider.is_available({"api_key": "sk-xxx"}) is True

    def test_is_available_without_api_key(self):
        provider = OpenAICompatProvider()
        assert provider.is_available({"api_key": ""}) is False
        assert provider.is_available({}) is False
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_providers.py::TestOpenAICompatProvider -v
```

Expected: FAIL — `OpenAICompatProvider` not defined.

- [ ] **Step 3: Create `OpenAICompatProvider`**

Create `backend/services/llm/providers/openai_compat.py`:

```python
"""OpenAI-compatible provider (SiliconFlow, DeepSeek, MiniMax, etc.)."""
import asyncio
import json
import re
import time
from typing import Optional, List, Dict, Any
from openai import AsyncOpenAI
from core.logging import log
from core.tracing import span
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse, ToolCall
from .base import BaseLLMProvider, ProviderError, FatalProviderError


class OpenAICompatProvider(BaseLLMProvider):
    """Provider for any OpenAI-compatible API.

    Stateless — config (api_key, base_url) comes per-call from ChainStep.
    """

    def __init__(self):
        self._clients: Dict[str, AsyncOpenAI] = {}

    def _get_client(self, api_key: str, base_url: str, timeout: int) -> AsyncOpenAI:
        key = f"{api_key}:{base_url}"
        if key not in self._clients:
            self._clients[key] = AsyncOpenAI(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout,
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
            if status and 400 <= status < 500 and status != 429:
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
            d: Dict[str, Any] = {"role": msg.role.value, "content": msg.content or ""}
            if msg.role.value == "assistant" and msg.tool_calls:
                d["tool_calls"] = [tc.to_openai_dict() for tc in msg.tool_calls]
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
```

- [ ] **Step 4: Remove `to_openai_dict` from AgentMessage**

In `backend/schemas/llm.py`, delete the `to_openai_dict` method (lines 142-155). Keep `to_anthropic_dict` for now (used by AnthropicProvider task). Keep `ToolCall.to_openai_dict` (used by executor for MCP).

- [ ] **Step 5: Remove `from_openai_dict` from LLMResponse**

In `backend/schemas/llm.py`, delete the `from_openai_dict` classmethod (lines 274-286) from `LLMResponse`. Keep `from_anthropic_response` for now.

- [ ] **Step 6: Run tests to verify**

```bash
cd backend && python -m pytest tests/test_providers.py -v
```

Expected: all tests pass.

- [ ] **Step 7: Verify existing tests still pass**

```bash
cd backend && python -m pytest tests/ -v --ignore=tests/test_providers.py
```

Expected: existing tests pass (none directly depend on removed AgentMessage.to_openai_dict or LLMResponse.from_openai_dict).

- [ ] **Step 8: Commit**

```bash
git add backend/services/llm/providers/openai_compat.py backend/schemas/llm.py backend/tests/test_providers.py
git commit -m "feat: extract OpenAICompatProvider from LLMService"
```

---

### Task 3: AnthropicProvider — extract from LLMService

**Files:**
- Create: `backend/services/llm/providers/anthropic.py`
- Modify: `backend/schemas/llm.py` (remove Anthropic conversion methods from AgentMessage + LLMResponse)
- Modify: `backend/tests/test_providers.py` (add conversion tests)

- [ ] **Step 1: Write failing tests for AnthropicProvider**

Append to `backend/tests/test_providers.py`:

```python
from services.llm.providers.anthropic import AnthropicProvider


class TestAnthropicProvider:
    def test_message_conversion_system_and_user(self):
        provider = AnthropicProvider()
        messages = [
            AgentMessage.system("You are a helpful assistant."),
            AgentMessage.user("Hello"),
        ]
        system_text, result = provider._agent_messages_to_anthropic(messages)
        assert system_text == "You are a helpful assistant."
        assert result == [{"role": "user", "content": "Hello"}]

    def test_message_conversion_merges_adjacent_same_role(self):
        provider = AnthropicProvider()
        messages = [
            AgentMessage.system("Rule 1"),
            AgentMessage.system("Rule 2"),
            AgentMessage.user("Part 1"),
            AgentMessage.user("Part 2"),
        ]
        system_text, result = provider._agent_messages_to_anthropic(messages)
        assert system_text == "Rule 1\n\nRule 2"
        assert len(result) == 1
        assert result[0]["role"] == "user"
        assert "Part 1" in result[0]["content"]
        assert "Part 2" in result[0]["content"]

    def test_message_conversion_first_must_be_user(self):
        provider = AnthropicProvider()
        messages = [
            AgentMessage.assistant(content="Hi, how can I help?"),
            AgentMessage.user("I need info"),
        ]
        system_text, result = provider._agent_messages_to_anthropic(messages)
        assert result[0]["role"] == "user"
        assert result[0]["content"] == "..."

    def test_message_conversion_empty_list(self):
        provider = AnthropicProvider()
        system_text, result = provider._agent_messages_to_anthropic([])
        assert system_text is None
        assert result == [{"role": "user", "content": "..."}]

    def test_tool_conversion_openai_to_anthropic(self):
        provider = AnthropicProvider()
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": "search",
                    "description": "Search the web",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ]
        result = provider._convert_tools_to_anthropic(openai_tools)
        assert len(result) == 1
        assert result[0]["name"] == "search"
        assert result[0]["description"] == "Search the web"
        assert "input_schema" in result[0]

    def test_tool_conversion_empty(self):
        provider = AnthropicProvider()
        assert provider._convert_tools_to_anthropic(None) is None
        assert provider._convert_tools_to_anthropic([]) is None

    def test_is_available_with_api_key(self):
        provider = AnthropicProvider()
        assert provider.is_available({"api_key": "sk-ant-xxx"}) is True

    def test_is_available_without_api_key(self):
        provider = AnthropicProvider()
        assert provider.is_available({"api_key": ""}) is False
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_providers.py::TestAnthropicProvider -v
```

Expected: FAIL — `AnthropicProvider` not defined.

- [ ] **Step 3: Create `AnthropicProvider`**

Create `backend/services/llm/providers/anthropic.py`:

```python
"""Anthropic native API provider."""
import time
from typing import Optional, List, Dict, Any
import anthropic
from anthropic import AsyncAnthropic
from core.logging import log
from core.tracing import span
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse, ToolCall, MessageRole
from .base import BaseLLMProvider, ProviderError, FatalProviderError


class AnthropicProvider(BaseLLMProvider):
    """Provider for Anthropic's native Messages API."""

    def __init__(self):
        self._clients: Dict[str, AsyncAnthropic] = {}

    def _get_client(self, api_key: str, base_url: str, timeout: int) -> AsyncAnthropic:
        key = f"{api_key}:{base_url}"
        if key not in self._clients:
            self._clients[key] = AsyncAnthropic(
                api_key=api_key,
                base_url=base_url,
                timeout=timeout,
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
            if 400 <= e.status_code < 500 and e.status_code != 429:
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
    # Message conversion (moved from LLMService + AgentMessage)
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

            # Merge adjacent same-role messages (Anthropic requires alternating)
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
        return {"role": "user", "content": msg.content or ""}

    # ------------------------------------------------------------------
    # Tool conversion (moved from LLMService)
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
    # Response parsing (moved from LLMResponse)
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
```

- [ ] **Step 4: Remove Anthropic conversion from schemas**

In `backend/schemas/llm.py`:

1. Delete `AgentMessage.to_anthropic_dict()` method (lines 157-198).
2. Delete `LLMResponse.from_anthropic_response()` classmethod (lines 288-316).
3. Delete `ToolCall.to_anthropic_dict()` and `ToolCall.from_anthropic_dict()` (lines 39-70) — no longer needed since AnthropicProvider handles conversion inline.

Verify `AgentMessage.from_dict()` still works (it doesn't depend on the removed methods).

- [ ] **Step 5: Run tests to verify**

```bash
cd backend && python -m pytest tests/test_providers.py -v
```

Expected: all tests pass.

- [ ] **Step 6: Run existing tests to check for regressions**

```bash
cd backend && python -m pytest tests/ -v --ignore=tests/test_providers.py
```

If any test fails due to removed methods, fix those tests.

- [ ] **Step 7: Commit**

```bash
git add backend/services/llm/providers/anthropic.py backend/schemas/llm.py backend/tests/test_providers.py
git commit -m "feat: extract AnthropicProvider from LLMService"
```

---

### Task 4: ChainStep + ChainRunner

**Files:**
- Create: `backend/services/llm/chain.py`
- Modify: `backend/tests/test_providers.py` (add ChainRunner tests)

- [ ] **Step 1: Write failing tests for ChainRunner**

Append to `backend/tests/test_providers.py`:

```python
import asyncio
from unittest.mock import Mock, AsyncMock
from services.llm.chain import ChainStep, ChainRunner
from services.llm.providers.base import BaseLLMProvider, ProviderError, FatalProviderError
from core.exceptions import LLMError


class TestChainRunner:
    @pytest.mark.asyncio
    async def test_first_step_succeeds(self):
        provider = Mock(spec=BaseLLMProvider)
        provider.chat_completion = AsyncMock(
            return_value=LLMResponse(content="success", model="m1")
        )
        runner = ChainRunner(
            steps=[ChainStep(provider_name="p1", model="m1", timeout_ms=5000, config={})],
            providers={"p1": provider},
        )
        result = await runner.run(
            messages=[AgentMessage.user("hi")],
            temperature=0.1, max_tokens=None, tools=None,
        )
        assert result.content == "success"
        provider.chat_completion.assert_called_once()

    @pytest.mark.asyncio
    async def test_falls_back_on_timeout(self):
        p1 = Mock(spec=BaseLLMProvider)
        p1.chat_completion = AsyncMock(side_effect=ProviderError("timeout"))
        p2 = Mock(spec=BaseLLMProvider)
        p2.chat_completion = AsyncMock(
            return_value=LLMResponse(content="fallback", model="m2")
        )
        runner = ChainRunner(
            steps=[
                ChainStep(provider_name="p1", model="m1", timeout_ms=1000, config={}),
                ChainStep(provider_name="p2", model="m2", timeout_ms=1000, config={}),
            ],
            providers={"p1": p1, "p2": p2},
        )
        result = await runner.run(
            messages=[AgentMessage.user("hi")],
            temperature=0.1, max_tokens=None, tools=None,
        )
        assert result.content == "fallback"
        p1.chat_completion.assert_called_once()
        p2.chat_completion.assert_called_once()

    @pytest.mark.asyncio
    async def test_stops_on_fatal_error(self):
        p1 = Mock(spec=BaseLLMProvider)
        p1.chat_completion = AsyncMock(side_effect=FatalProviderError("401"))
        p2 = Mock(spec=BaseLLMProvider)
        p2.chat_completion = AsyncMock(
            return_value=LLMResponse(content="should not reach", model="m2")
        )
        runner = ChainRunner(
            steps=[
                ChainStep(provider_name="p1", model="m1", timeout_ms=1000, config={}),
                ChainStep(provider_name="p2", model="m2", timeout_ms=1000, config={}),
            ],
            providers={"p1": p1, "p2": p2},
        )
        with pytest.raises(LLMError) as exc:
            await runner.run(
                messages=[AgentMessage.user("hi")],
                temperature=0.1, max_tokens=None, tools=None,
            )
        assert "fatal" in str(exc.value).lower() or "401" in str(exc.value)
        p1.chat_completion.assert_called_once()
        p2.chat_completion.assert_not_called()

    @pytest.mark.asyncio
    async def test_exhausted_chain_raises(self):
        p1 = Mock(spec=BaseLLMProvider)
        p1.chat_completion = AsyncMock(side_effect=ProviderError("503"))
        runner = ChainRunner(
            steps=[ChainStep(provider_name="p1", model="m1", timeout_ms=1000, config={})],
            providers={"p1": p1},
        )
        with pytest.raises(LLMError) as exc:
            await runner.run(
                messages=[AgentMessage.user("hi")],
                temperature=0.1, max_tokens=None, tools=None,
            )
        assert "All" in str(exc.value) or "exhausted" in str(exc.value).lower()

    def test_chain_step_defaults(self):
        step = ChainStep(provider_name="openai_compat", model="gpt-4", timeout_ms=15000)
        assert step.config == {}
        assert step.provider_name == "openai_compat"
        assert step.model == "gpt-4"
        assert step.timeout_ms == 15000
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/test_providers.py::TestChainRunner -v
```

Expected: FAIL — `ChainStep` / `ChainRunner` not defined.

- [ ] **Step 3: Create `chain.py`**

Create `backend/services/llm/chain.py`:

```python
"""Model chain and chain runner for linear fallback."""
import asyncio
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from core.logging import log
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse
from .providers.base import BaseLLMProvider, ProviderError, FatalProviderError


@dataclass
class ChainStep:
    """One step in a model chain.

    Attributes:
        provider_name: Registered provider key ("anthropic", "openai_compat").
        model: Provider-specific model ID.
        timeout_ms: Per-step timeout in milliseconds.
        config: Provider-specific config dict (api_key, base_url, etc.).
    """
    provider_name: str
    model: str
    timeout_ms: int
    config: Dict[str, Any] = field(default_factory=dict)


class ChainRunner:
    """Execute a linear model chain with fallback.

    Iterates through chain steps in order. On hard failure (timeout, 5xx,
    429, connection error) moves to the next step. On client error (4xx
    except 429) stops immediately.

    Usage:
        runner = ChainRunner(steps, providers)
        response = await runner.run(messages, temperature, max_tokens, tools)
    """

    def __init__(
        self,
        steps: List[ChainStep],
        providers: Dict[str, BaseLLMProvider],
    ):
        if not steps:
            raise ValueError("Chain must have at least one step")
        self.steps = steps
        self.providers = providers

    async def run(
        self,
        messages: List[AgentMessage],
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
    ) -> LLMResponse:
        errors: List[str] = []
        for i, step in enumerate(self.steps):
            provider = self.providers.get(step.provider_name)
            if not provider:
                errors.append(f"{step.model}: provider '{step.provider_name}' not found")
                continue

            try:
                result = await provider.chat_completion(
                    model=step.model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                    timeout_ms=step.timeout_ms,
                    config=step.config,
                )
                if i > 0:
                    log.warning(
                        f"[LLM Chain] Fallback to step {i}: "
                        f"{step.provider_name}/{step.model} succeeded"
                    )
                log.info(
                    f"[LLM Chain] Step {i}: {step.provider_name}/{step.model} "
                    f"→ OK ({result.duration_ms}ms, "
                    f"{result.usage.get('prompt_tokens', 0)}/"
                    f"{result.usage.get('completion_tokens', 0)} tokens)"
                )
                return result

            except asyncio.TimeoutError:
                msg = f"{step.model}: timeout ({step.timeout_ms}ms)"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

            except FatalProviderError as e:
                msg = f"{step.model}: fatal - {e}"
                log.error(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)
                break  # 4xx → stop chain

            except ProviderError as e:
                msg = f"{step.model}: {e}"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

            except Exception as e:
                msg = f"{step.model}: {type(e).__name__}: {e}"
                log.warning(f"[LLM Chain] Step {i}: {step.provider_name}/{msg}")
                errors.append(msg)

        raise LLMError(
            f"All {len(self.steps)} model(s) exhausted: {'; '.join(errors)}"
        )
```

- [ ] **Step 4: Run all tests**

```bash
cd backend && python -m pytest tests/test_providers.py -v
```

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add backend/services/llm/chain.py backend/tests/test_providers.py
git commit -m "feat: add ChainStep and ChainRunner for linear model fallback"
```

---

### Task 5: Provider registry + factory functions

**Files:**
- Modify: `backend/services/llm/providers/__init__.py`

- [ ] **Step 1: Replace `providers/__init__.py` with registry and factories**

```python
"""LLM provider registry and factory functions."""
import os
import logging
from typing import Dict, List
from core.config import Settings
from .base import BaseLLMProvider
from .openai_compat import OpenAICompatProvider
from .anthropic import AnthropicProvider
from ..chain import ChainStep, ChainRunner

log = logging.getLogger(__name__)


def build_providers() -> Dict[str, BaseLLMProvider]:
    """Create the provider registry.

    Only creates provider instances that have at least one configured
    credential in the environment.
    """
    providers: Dict[str, BaseLLMProvider] = {}

    # Anthropic provider (only if creds exist)
    anthropic = AnthropicProvider()
    providers["anthropic"] = anthropic

    # OpenAI-compat provider (always available — config comes per-step)
    providers["openai_compat"] = OpenAICompatProvider()

    return providers


def _get_provider_config(provider_name: str) -> dict:
    """Read LLM_PROVIDER_<NAME>_* env vars into a config dict."""
    prefix = f"LLM_PROVIDER_{provider_name.upper()}_"
    config: dict = {}
    for key, value in os.environ.items():
        if key.upper().startswith(prefix):
            field = key[len(prefix):].lower()
            config[field] = value
    return config


def _build_legacy_chain(settings: Settings) -> List[ChainStep]:
    """Build chain from legacy flat config fields (deprecated)."""
    import warnings
    warnings.warn(
        "Using deprecated flat LLM config. Set LLM_CHAIN instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    steps = []
    if settings.siliconflow_api_key and settings.siliconflow_model:
        steps.append(ChainStep(
            provider_name="openai_compat",
            model=settings.siliconflow_model,
            timeout_ms=settings.siliconflow_timeout * 1000,
            config={
                "api_key": settings.siliconflow_api_key,
                "base_url": settings.siliconflow_base_url,
            },
        ))
    if settings.siliconflow_fallback_model and settings.siliconflow_api_key:
        base_url = (
            settings.siliconflow_fallback_base_url
            or settings.siliconflow_base_url
        )
        steps.append(ChainStep(
            provider_name="openai_compat",
            model=settings.siliconflow_fallback_model,
            timeout_ms=settings.siliconflow_timeout * 1000,
            config={
                "api_key": settings.siliconflow_api_key,
                "base_url": base_url,
            },
        ))
    # Anthropic legacy
    if settings.anthropic_api_key and settings.anthropic_model:
        steps.append(ChainStep(
            provider_name="anthropic",
            model=settings.anthropic_model,
            timeout_ms=settings.anthropic_timeout * 1000,
            config={
                "api_key": settings.anthropic_api_key,
                "base_url": settings.anthropic_base_url or "https://api.anthropic.com",
                "max_tokens": settings.anthropic_max_tokens,
            },
        ))
    return steps


def build_chain(settings: Settings) -> ChainRunner:
    """Build ChainRunner from settings.

    Parses LLM_CHAIN env var: "provider:model:timeout,provider:model:timeout,..."

    Falls back to legacy config if LLM_CHAIN is empty.
    """
    providers = build_providers()
    chain_str = settings.llm_chain.strip()

    if not chain_str:
        steps = _build_legacy_chain(settings)
        if not steps:
            raise ValueError(
                "No LLM chain configured. Set LLM_CHAIN or legacy provider config."
            )
        log.warning("Using legacy LLM config — set LLM_CHAIN for chain fallback")
        return ChainRunner(steps, providers)

    steps: List[ChainStep] = []
    for item in chain_str.split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split(":")
        if len(parts) < 3:
            log.warning(f"Skipping invalid chain entry: {item}")
            continue

        provider_alias = parts[0].strip()
        model = parts[1].strip()
        try:
            timeout_s = float(parts[2].strip())
        except ValueError:
            log.warning(f"Invalid timeout in chain entry: {item}")
            continue

        # Map alias to provider type
        provider_type = "anthropic" if provider_alias == "anthropic" else "openai_compat"

        # Read provider config from env vars
        config = _get_provider_config(provider_alias)

        # Skip entries without credentials (provider will still try, but log)
        if not config.get("api_key"):
            # Anthropic entries hard-require api_key
            if provider_type == "anthropic":
                log.warning(
                    f"Skipping chain entry '{provider_alias}:{model}' — "
                    f"no LLM_PROVIDER_{provider_alias.upper()}_API_KEY set"
                )
                continue

        steps.append(ChainStep(
            provider_name=provider_type,
            model=model,
            timeout_ms=int(timeout_s * 1000),
            config=config,
        ))

    if not steps:
        raise ValueError(f"No valid chain steps parsed from LLM_CHAIN: {chain_str}")

    return ChainRunner(steps, providers)
```

- [ ] **Step 2: Run existing tests to verify import works**

```bash
cd backend && python -c "from services.llm.providers import build_chain, build_providers; print('OK')"
```

Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add backend/services/llm/providers/__init__.py
git commit -m "feat: add provider registry and chain factory functions"
```

---

### Task 6: Refactor LLMService to thin facade

**Files:**
- Modify: `backend/services/llm/llm_service.py`
- Modify: `backend/services/llm/__init__.py`

- [ ] **Step 1: Rewrite `LLMService`**

Replace the entire content of `backend/services/llm/llm_service.py`:

```python
"""
LLM service — thin facade over provider chain.

Business code uses AgentMessage / LLMResponse.
All provider-specific conversion happens inside each provider class.
"""
import asyncio
from typing import Optional, List, Dict, Any, AsyncGenerator
from core.config import get_settings
from core.logging import log
from core.exceptions import LLMError
from schemas.llm import AgentMessage, LLMResponse
from .providers import build_chain, build_providers
from .providers.base import BaseLLMProvider, ProviderError, FatalProviderError

settings = get_settings()


class LLMService:
    """LLM service — composes provider registry + chain runner.

    Usage:
        llm = LLMService()
        response = await llm.chat_completion(messages=[...])

    The chain is defined by LLM_CHAIN env var. On failure,
    each step falls through to the next. Pass model="..." to
    bypass the chain and call a specific model directly.
    """

    def __init__(self):
        self._providers = build_providers()
        self._chain_runner = build_chain(settings)
        self.primary_model = self._chain_runner.steps[0].model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def chat_completion(
        self,
        messages: List[AgentMessage],
        temperature: float = 0.1,
        max_tokens: Optional[int] = None,
        stream: bool = False,
        tools: Optional[List[Dict[str, Any]]] = None,
        model: Optional[str] = None,
    ) -> LLMResponse:
        """Get chat completion with automatic chain fallback.

        Args:
            messages: Provider-agnostic AgentMessage list.
            temperature: Sampling temperature.
            max_tokens: Max output tokens.
            stream: If True, returns a generator (chain fallback not supported).
            tools: OpenAI-format tool schemas.
            model: If set, bypass chain and call this model directly.

        Returns:
            Unified LLMResponse.
        """
        if model:
            return await self._direct_call(
                model=model, messages=messages, temperature=temperature,
                max_tokens=max_tokens, tools=tools,
            )

        if stream:
            # Streaming does not support chain fallback yet
            return await self._stream_completion(
                messages=messages, model=self.primary_model,
                temperature=temperature, max_tokens=max_tokens,
            )

        return await self._chain_runner.run(
            messages=messages, temperature=temperature,
            max_tokens=max_tokens, tools=tools,
        )

    # ------------------------------------------------------------------
    # Direct call (bypass chain)
    # ------------------------------------------------------------------

    async def _direct_call(
        self,
        model: str,
        messages: List[AgentMessage],
        temperature: float,
        max_tokens: Optional[int],
        tools: Optional[List[Dict[str, Any]]],
    ) -> LLMResponse:
        """Call a specific model directly, bypassing the chain."""
        if model.lower().startswith("claude-"):
            provider = self._providers.get("anthropic")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "anthropic"),
                self._chain_runner.steps[0],
            )
        else:
            provider = self._providers.get("openai_compat")
            step = next(
                (s for s in self._chain_runner.steps if s.provider_name == "openai_compat"),
                self._chain_runner.steps[0],
            )

        if not provider:
            raise LLMError(f"No provider available for model '{model}'")

        return await provider.chat_completion(
            model=model, messages=messages, temperature=temperature,
            max_tokens=max_tokens, tools=tools,
            timeout_ms=60000, config=step.config,
        )

    # ------------------------------------------------------------------
    # Streaming (OpenAI-compat only, no chain fallback)
    # ------------------------------------------------------------------

    async def _stream_completion(
        self,
        messages: List[AgentMessage],
        model: str,
        temperature: float,
        max_tokens: Optional[int],
    ) -> AsyncGenerator[str, None]:
        """Stream tokens from the primary OpenAI-compat provider."""
        provider = self._providers.get("openai_compat")
        if not provider:
            raise LLMError("No OpenAI-compat provider available for streaming")

        # Find first openai_compat step for config
        step = next(
            (s for s in self._chain_runner.steps if s.provider_name == "openai_compat"),
            None,
        )
        if not step:
            raise LLMError("No OpenAI-compat chain step configured")

        openai_messages = provider._agent_messages_to_openai(messages)
        client = provider._get_client(
            api_key=step.config.get("api_key", ""),
            base_url=step.config.get("base_url", ""),
            timeout=step.timeout_ms,
        )
        try:
            stream = await client.chat.completions.create(
                model=model,
                messages=openai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception as e:
            log.error(f"LLM streaming error: {e}")
            raise LLMError(f"Failed to stream completion: {str(e)}")

    # ------------------------------------------------------------------
    # Helper methods — now use chat_completion() internally
    # ------------------------------------------------------------------

    async def rewrite_question(
        self, question: str, history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        """Rewrite question using conversation history."""
        from ..tools import PromptService

        history_block = "\n".join(
            [f"{msg['role']}: {msg['content']}" for msg in history]
        ) if history else "无"

        prompt_template = PromptService.get_prompt("rewrite_question")
        user_prompt = prompt_template.format(history=history_block, query=question)

        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=500,
            )
            content = response.content
            rewritten = question
            rewrite_type = "none"
            for line in content.split("\n"):
                if line.startswith("REWRITTEN:"):
                    rewritten = line.replace("REWRITTEN:", "").strip()
                elif line.startswith("TYPE:"):
                    rewrite_type = line.replace("TYPE:", "").strip().lower()
            return {
                "original_question": question,
                "rewritten_question": rewritten,
                "rewrite_type": rewrite_type,
                "model_used": response.model,
            }
        except Exception as e:
            log.error(f"Question rewrite error: {e}")
            return {
                "original_question": question,
                "rewritten_question": question,
                "rewrite_type": "none",
                "model_used": self.primary_model,
            }

    async def identify_intent(self, question: str) -> Dict[str, Any]:
        """Identify user intent."""
        from ..tools import PromptService

        user_prompt = PromptService.get_prompt("intent_classification", question=question)
        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=200,
            )
            content = response.content
            intent = "fact_query"
            confidence = 0.9
            entities = []
            for line in content.split("\n"):
                if line.startswith("INTENT:"):
                    intent = line.replace("INTENT:", "").strip()
                elif line.startswith("CONFIDENCE:"):
                    try:
                        confidence = float(line.replace("CONFIDENCE:", "").strip())
                    except Exception:
                        confidence = 0.9
                elif line.startswith("ENTITIES:"):
                    entities_str = line.replace("ENTITIES:", "").strip()
                    if entities_str and entities_str.lower() != "none":
                        entities = [e.strip() for e in entities_str.split(",")]
            return {
                "question": question,
                "intent": intent,
                "confidence": confidence,
                "entities": entities,
                "model_used": response.model,
            }
        except Exception as e:
            log.error(f"Intent identification error: {e}")
            return {
                "question": question,
                "intent": "fact_query",
                "confidence": 0.9,
                "entities": [],
                "model_used": self.primary_model,
            }

    async def summarize_conversation(
        self, messages: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """Generate conversation summary."""
        from ..tools import PromptService

        history_block = "\n".join(
            [f"{msg['role']}: {msg['content']}" for msg in messages]
        )
        prompt_template = PromptService.get_prompt("summarize_conversation")
        user_prompt = (
            f"{prompt_template}\n\n"
            f"【对话历史】\n{history_block}\n\n"
            f"【输出格式】\n请按上述格式输出。"
        )

        try:
            response = await self.chat_completion(
                messages=[AgentMessage.user(user_prompt)],
                temperature=0.3,
                max_tokens=800,
            )
            content = response.content
            summary = ""
            key_points = []
            entities = []
            current_section = None
            for line in content.split("\n"):
                line = line.strip()
                if line.startswith("SUMMARY:"):
                    current_section = "summary"
                    summary = line.replace("SUMMARY:", "").strip()
                elif line.startswith("KEY_POINTS:"):
                    current_section = "key_points"
                elif line.startswith("ENTITIES:"):
                    current_section = "entities"
                elif line.startswith("- ") and current_section == "key_points":
                    key_points.append(line.replace("- ", ""))
                elif line.startswith("- ") and current_section == "entities":
                    entities.append(line.replace("- ", ""))
            return {"summary": summary, "key_points": key_points, "entities": entities}
        except Exception as e:
            log.error(f"Conversation summarization error: {e}")
            return {"summary": "", "key_points": [], "entities": []}
```

- [ ] **Step 2: Update `__init__.py` exports**

In `backend/services/llm/__init__.py`:

```python
"""LLM services."""
from .llm_service import LLMService
from .embedding_service import EmbeddingService
from .rerank_service import RerankService

__all__ = ["LLMService", "EmbeddingService", "RerankService"]
```

(No functional change — exports remain the same.)

- [ ] **Step 3: Run all tests**

```bash
cd backend && python -m pytest tests/ -v
```

Fix any failures. Common issues:
- Imports that reference removed LLMService methods — update to use provider equivalents.
- `_stream_completion` signature change — verify callers in `orchestrator.py` line 288 still work.

- [ ] **Step 4: Fix orchestrator's stream_query if needed**

The `stream_query` method in `orchestrator.py` calls `self.llm._stream_completion(messages, model, temperature, max_tokens)` with dicts, not AgentMessages. Update the call at line 288:

In `backend/services/agent/orchestrator.py`, change the stream call to use AgentMessage:

```python
# Old (line 286-291):
async for token in self.llm._stream_completion(
    messages, self.llm.primary_model, 0.7, None
):

# New:
agent_messages = [AgentMessage(
    role=MessageRole(msg["role"]),
    content=msg["content"]
) for msg in messages]
async for token in self.llm._stream_completion(
    agent_messages, self.llm.primary_model, 0.7, None
):
```

Add import at top: `from schemas.llm import AgentMessage, MessageRole`.

- [ ] **Step 5: Commit**

```bash
git add backend/services/llm/llm_service.py backend/services/llm/__init__.py backend/services/agent/orchestrator.py
git commit -m "refactor: LLMService becomes thin facade over provider chain"
```

---

### Task 7: Update buffer_service.py

**Files:**
- Modify: `backend/services/conversation/buffer_service.py`

- [ ] **Step 1: Fix summarize_conversation usage**

In `backend/services/conversation/buffer_service.py`, the `summarize_conversation` method now uses `chat_completion()` internally which expects `AgentMessage`. But the input is raw dicts. No change needed — the helper already takes `List[Dict[str, str]]` and creates an `AgentMessage.user(...)` internally. This is compatible.

Verify by running the buffer service tests:

```bash
cd backend && python -m pytest tests/ -v -k "buffer"
```

- [ ] **Step 2: Commit (if changes needed)**

If no changes needed, skip commit. Otherwise:

```bash
git add backend/services/conversation/buffer_service.py
git commit -m "fix: update buffer_service for new LLMService"
```

---

### Task 8: Integration verification

- [ ] **Step 1: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: all tests pass.

- [ ] **Step 2: Verify import chain**

```bash
cd backend && python -c "
from services.llm import LLMService
from services.llm.providers import build_chain, build_providers
from services.llm.chain import ChainStep, ChainRunner
from services.llm.providers.base import BaseLLMProvider, ProviderError, FatalProviderError
from services.llm.providers.openai_compat import OpenAICompatProvider
from services.llm.providers.anthropic import AnthropicProvider
print('All imports OK')
"
```

Expected: `All imports OK`

- [ ] **Step 3: Test chain building with env vars**

```bash
cd backend && python -c "
import os
os.environ['LLM_CHAIN'] = 'anthropic:claude-sonnet-4-6:30,openai:gpt-4:15'
os.environ['LLM_PROVIDER_ANTHROPIC_API_KEY'] = 'test-key'
os.environ['LLM_PROVIDER_OPENAI_API_KEY'] = 'test-key'
from core.config import get_settings
from services.llm.providers import build_chain
settings = get_settings()
settings.llm_chain = os.environ['LLM_CHAIN']
runner = build_chain(settings)
assert len(runner.steps) == 2
assert runner.steps[0].provider_name == 'anthropic'
assert runner.steps[0].model == 'claude-sonnet-4-6'
assert runner.steps[0].timeout_ms == 30000
assert runner.steps[1].provider_name == 'openai_compat'
assert runner.steps[1].model == 'gpt-4'
print(f'Chain: {len(runner.steps)} steps OK')
"
```

Expected: `Chain: 2 steps OK`

- [ ] **Step 4: Final commit**

```bash
git add -A
git commit -m "chore: final integration verification after LLM chain refactor"
```
