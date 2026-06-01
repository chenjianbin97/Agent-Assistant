"""Tests for ConversationManager."""
import sys
from unittest.mock import MagicMock

# Mock fastmcp before importing agent modules
_fastmcp = MagicMock()
_fastmcp.Client = MagicMock()
sys.modules["fastmcp"] = _fastmcp
sys.modules["fastmcp.client"] = MagicMock()
_fastmcp_transports = MagicMock()
_fastmcp_transports.StdioTransport = MagicMock()
_fastmcp_transports.StreamableHttpTransport = MagicMock()
sys.modules["fastmcp.client.transports"] = _fastmcp_transports

import pytest


@pytest.fixture
def manager():
    from services.agent.conversation_manager import ConversationManager
    return ConversationManager()


@pytest.mark.asyncio
async def test_get_or_create_returns_same_runtime(manager):
    rt1 = await manager.get_or_create("conv-1")
    rt2 = await manager.get_or_create("conv-1")
    assert rt1 is rt2


@pytest.mark.asyncio
async def test_get_or_create_different_ids(manager):
    rt1 = await manager.get_or_create("conv-1")
    rt2 = await manager.get_or_create("conv-2")
    assert rt1 is not rt2
    assert rt1.conversation_id == "conv-1"
    assert rt2.conversation_id == "conv-2"


@pytest.mark.asyncio
async def test_destroy_removes_runtime(manager):
    rt = await manager.get_or_create("conv-1")
    await manager.destroy("conv-1")
    assert manager.get("conv-1") is None


@pytest.mark.asyncio
async def test_destroy_fires_on_destroy_hook(manager):
    hook_called = []
    async def on_destroy_hook(**kwargs):
        hook_called.append(True)

    rt = await manager.get_or_create("conv-1", hooks={"on_destroy": [on_destroy_hook]})
    await manager.destroy("conv-1")
    assert len(hook_called) == 1


@pytest.mark.asyncio
async def test_overrides_merge_with_defaults(manager):
    manager._default_config = {"max_iterations": 5}
    rt = await manager.get_or_create("conv-1", system_prompt_template="custom")
    assert rt.max_iterations == 5
    assert rt.system_prompt_template == "custom"


def test_get_returns_none_for_unknown(manager):
    assert manager.get("nonexistent") is None
