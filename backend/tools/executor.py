"""ToolExecutor - aggregates tool schemas, dispatches execution to backends."""
from typing import Any, Protocol


class ToolBackend(Protocol):
    """后端接口：工具发现 + 执行。"""
    def supports(self, tool_name: str) -> bool: ...
    async def get_tool_schemas(self) -> list[dict[str, Any]]: ...
    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]: ...


class ToolNotFoundError(Exception):
    """工具未在任何后端找到。"""
    pass


class ToolExecutor:
    """工具分发器 — 按顺序匹配后端，第一个 supports() 的后端处理执行。"""

    def __init__(self, backends: list[ToolBackend] | None = None):
        if backends is not None:
            self._backends = backends
        else:
            from .system_tool_backend import SystemToolBackend
            from .mcp_tool_backend import MCPToolBackend
            self._backends = [SystemToolBackend(), MCPToolBackend()]

    async def get_all_tools(self) -> list[dict[str, Any]]:
        """聚合所有后端的工具 schema，按名称去重（保留首次出现）。"""
        seen: set[str] = set()
        tools: list[dict[str, Any]] = []
        for backend in self._backends:
            for tool in await backend.get_tool_schemas():
                name = tool.get("function", {}).get("name", "")
                if name and name not in seen:
                    seen.add(name)
                    tools.append(tool)
        return tools

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        """路由到第一个支持该工具的后端执行。"""
        for backend in self._backends:
            if backend.supports(tool_name):
                return await backend.execute(tool_name, args)
        raise ToolNotFoundError(f"Tool '{tool_name}' not found in any backend")
