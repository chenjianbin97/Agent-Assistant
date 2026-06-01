"""MCPToolBackend - delegates to global MCPManager for external MCP tools."""
from typing import Any


class MCPToolBackend:
    """MCP 工具后端 — 持有全局 MCPManager 引用，委托工具发现和执行。"""

    def __init__(self):
        self._mcp = None

    async def _ensure_mcp(self):
        if self._mcp is None:
            from tools import get_mcp_manager
            self._mcp = await get_mcp_manager()
        return self._mcp

    def supports(self, tool_name: str) -> bool:
        # MCP 后端接受所有非系统工具；ToolExecutor 按顺序先匹配 SystemToolBackend
        return True

    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        mcp = await self._ensure_mcp()
        return mcp.get_all_tools()

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        mcp = await self._ensure_mcp()
        return await mcp.call_tool(tool_name, args)
