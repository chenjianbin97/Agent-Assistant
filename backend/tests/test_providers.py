"""Tests for LLM providers and chain runner."""
import asyncio
from unittest.mock import Mock, AsyncMock
from schemas.llm import AgentMessage, LLMResponse, ToolCall, MessageRole
import pytest
from services.llm.providers.base import BaseLLMProvider, ProviderError, FatalProviderError
from services.llm.chain import ChainStep, ChainRunner
from core.exceptions import LLMError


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
    def test_provider_error_message_and_type(self):
        err = ProviderError("timeout")
        assert str(err) == "timeout"
        assert isinstance(err, Exception)

    def test_fatal_provider_error_message_and_type(self):
        err = FatalProviderError("unauthorized")
        assert str(err) == "unauthorized"
        assert isinstance(err, Exception)


class TestCompleteProvider:
    @pytest.mark.asyncio
    async def test_full_concrete_provider_works(self):
        from schemas.llm import LLMResponse

        class FullProvider(BaseLLMProvider):
            async def chat_completion(self, model, messages, temperature,
                                       max_tokens, tools, timeout_ms, config):
                return LLMResponse(content="test", model=model)

            def is_available(self, config):
                return True

        provider = FullProvider()
        result = await provider.chat_completion(
            model="test-model", messages=[], temperature=0.5,
            max_tokens=100, tools=None, timeout_ms=5000, config={},
        )
        assert isinstance(result, LLMResponse)
        assert result.content == "test"
        assert result.model == "test-model"


class TestOpenAICompatProvider:
    def test_message_conversion_simple(self):
        from services.llm.providers.openai_compat import OpenAICompatProvider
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
        from services.llm.providers.openai_compat import OpenAICompatProvider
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
        from services.llm.providers.openai_compat import OpenAICompatProvider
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
        from services.llm.providers.openai_compat import OpenAICompatProvider
        provider = OpenAICompatProvider()
        assert provider._parse_deepseek_dsml("No DSML here") is None
        assert provider._parse_deepseek_dsml("") is None

    def test_is_available_with_api_key(self):
        from services.llm.providers.openai_compat import OpenAICompatProvider
        provider = OpenAICompatProvider()
        assert provider.is_available({"api_key": "sk-xxx"}) is True

    def test_is_available_without_api_key(self):
        from services.llm.providers.openai_compat import OpenAICompatProvider
        provider = OpenAICompatProvider()
        assert provider.is_available({"api_key": ""}) is False
        assert provider.is_available({}) is False


class TestAnthropicProvider:
    def test_message_conversion_system_and_user(self):
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        messages = [
            AgentMessage.system("You are a helpful assistant."),
            AgentMessage.user("Hello"),
        ]
        system_text, result = provider._agent_messages_to_anthropic(messages)
        assert system_text == "You are a helpful assistant."
        assert result == [{"role": "user", "content": "Hello"}]

    def test_message_conversion_merges_adjacent_same_role(self):
        from services.llm.providers.anthropic import AnthropicProvider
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
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        messages = [
            AgentMessage.assistant(content="Hi, how can I help?"),
            AgentMessage.user("I need info"),
        ]
        system_text, result = provider._agent_messages_to_anthropic(messages)
        assert result[0]["role"] == "user"
        assert result[0]["content"] == "..."

    def test_message_conversion_empty_list(self):
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        system_text, result = provider._agent_messages_to_anthropic([])
        assert system_text is None
        assert result == [{"role": "user", "content": "..."}]

    def test_tool_conversion_openai_to_anthropic(self):
        from services.llm.providers.anthropic import AnthropicProvider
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
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        assert provider._convert_tools_to_anthropic(None) is None
        assert provider._convert_tools_to_anthropic([]) is None

    def test_is_available_with_api_key(self):
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        assert provider.is_available({"api_key": "sk-ant-xxx"}) is True

    def test_is_available_without_api_key(self):
        from services.llm.providers.anthropic import AnthropicProvider
        provider = AnthropicProvider()
        assert provider.is_available({"api_key": ""}) is False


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
