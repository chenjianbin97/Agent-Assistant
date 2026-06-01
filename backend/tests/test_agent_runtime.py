"""Tests for AgentRuntime hook invocation and permission checks."""
import sys
from unittest.mock import MagicMock, AsyncMock, patch

# Mock fastmcp before importing agent modules (pre-existing version mismatch)
_fastmcp = MagicMock()
_fastmcp.Client = MagicMock()
sys.modules["fastmcp"] = _fastmcp
sys.modules["fastmcp.client"] = MagicMock()
_fastmcp_transports = MagicMock()
_fastmcp_transports.StdioTransport = MagicMock()
_fastmcp_transports.StreamableHttpTransport = MagicMock()
sys.modules["fastmcp.client.transports"] = _fastmcp_transports

import pytest
import asyncio
from services.agent.permission_policy import PermissionPolicy


class TestAgentRuntimeHooks:
    def test_fire_hooks_calls_registered_callbacks(self):
        from services.agent.hooks import default_hooks
        from services.agent.runtime import AgentRuntime

        calls = []
        async def my_hook(**kwargs):
            calls.append(kwargs)

        hooks = default_hooks()
        hooks["before_loop"].append(my_hook)

        runtime = AgentRuntime(conversation_id="test", hooks=hooks)

        asyncio.run(runtime._fire_hooks("before_loop", runtime=runtime))
        assert len(calls) == 1
        assert calls[0]["runtime"] is runtime

    def test_hook_exception_does_not_interrupt(self):
        from services.agent.hooks import default_hooks
        from services.agent.runtime import AgentRuntime

        async def bad_hook(**kwargs):
            raise RuntimeError("hook failed")

        async def good_hook(**kwargs):
            pass

        hooks = default_hooks()
        hooks["before_loop"].extend([bad_hook, good_hook])

        runtime = AgentRuntime(conversation_id="test", hooks=hooks)

        # Should not raise
        asyncio.run(runtime._fire_hooks("before_loop", runtime=runtime))

    def test_permission_policy_denies_tool_in_run(self):
        from services.agent.runtime import AgentRuntime
        from services.agent.permission_policy import PermissionPolicy

        runtime = AgentRuntime(
            conversation_id="test",
            permission_policy=PermissionPolicy(deny={"rag_retrieve"}),
        )
        assert not runtime.permission_policy.is_allowed("rag_retrieve")
        assert runtime.permission_policy.is_allowed("other_tool")

    def test_system_prompt_template_default(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        assert runtime.system_prompt_template == "assistant"

    def test_custom_system_prompt_template(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(
            conversation_id="test",
            system_prompt_template="agent_system",
            system_prompt_vars={"kb_name": "TestKB"},
        )
        assert runtime.system_prompt_template == "agent_system"
        assert runtime.system_prompt_vars == {"kb_name": "TestKB"}

    def test_default_max_iterations(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        assert runtime.max_iterations == 10

    def test_custom_max_iterations(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test", max_iterations=5)
        assert runtime.max_iterations == 5

    def test_build_system_prompt_calls_prompt_service(self):
        from services.agent.runtime import AgentRuntime
        runtime = AgentRuntime(conversation_id="test")
        with patch("services.agent.runtime.PromptService") as mock_ps:
            mock_ps.get_prompt.return_value = "rendered"
            result = runtime._build_system_prompt()
            assert result == "rendered"
            mock_ps.get_prompt.assert_called_once()
            assert mock_ps.get_prompt.call_args[0][0] == "assistant"
            assert "current_time" in mock_ps.get_prompt.call_args[1]
