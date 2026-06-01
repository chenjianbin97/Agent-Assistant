"""Tests for ToolExecutor."""
import pytest
import asyncio
from unittest.mock import AsyncMock
from services.agent.tool_executor import ToolExecutor, ToolNotFoundError


class FakeBackend:
    def __init__(self, name, tool_schemas=None):
        self.name = name
        self._schemas = tool_schemas or []
        self.execute = AsyncMock(return_value={"status": "success", "result": "ok", "isError": False})

    def supports(self, tool_name):
        return any(
            t.get("function", {}).get("name") == tool_name
            for t in self._schemas
        )

    async def get_tool_schemas(self):
        return self._schemas


@pytest.fixture
def executor():
    b1 = FakeBackend("sys", [
        {"type": "function", "function": {"name": "rag_retrieve", "description": "test"}},
    ])
    b2 = FakeBackend("mcp", [
        {"type": "function", "function": {"name": "rag_retrieve", "description": "dup"}},
        {"type": "function", "function": {"name": "external_tool", "description": "mcp only"}},
    ])
    return ToolExecutor(backends=[b1, b2])


class TestToolExecutor:
    def test_get_all_tools_deduplicates_by_name(self, executor):
        tools = asyncio.run(executor.get_all_tools())
        names = [t["function"]["name"] for t in tools]
        assert names == ["rag_retrieve", "external_tool"]

    def test_execute_routes_to_first_matching_backend(self, executor):
        result = asyncio.run(executor.execute("external_tool", {}))
        assert result["result"] == "ok"

    def test_execute_raises_for_unknown_tool(self, executor):
        with pytest.raises(ToolNotFoundError):
            asyncio.run(executor.execute("nonexistent", {}))

    def test_system_backend_wins_for_duplicate_tools(self, executor):
        tools = asyncio.run(executor.get_all_tools())
        rag = [t for t in tools if t["function"]["name"] == "rag_retrieve"][0]
        assert rag["function"]["description"] == "test"  # from b1, not "dup" from b2
