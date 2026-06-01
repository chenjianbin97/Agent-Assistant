"""
MCP Manager - 配置驱动的多 MCP Server 管理器

支持：
1. 从 JSON 配置文件加载多个 MCP Server
2. stdio / sse 两种传输模式
3. 自动连接与健康检查
4. 聚合所有 Server 的工具 schema
5. 按工具名路由调用
"""
import json
import os
from typing import Dict, Any, List, Optional
from fastmcp import Client as FastMCPClient
from fastmcp.client.transports import StdioTransport, StreamableHttpTransport
from core.logging import log
from .mcp_server_config import load_mcp_config, ServerConfig

# backend 目录绝对路径
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class ServerConnection:
    """单个 MCP Server 连接封装"""

    def __init__(self, name: str, config: ServerConfig):
        self.name = name
        self.config = config
        self.tools: List[Dict[str, Any]] = []
        self.healthy = False
        self.last_error: Optional[str] = None
        self._client: Optional[FastMCPClient] = None
        self._transport = self._create_transport()

    def _create_transport(self):
        if self.config.transport == "sse":
            if not self.config.url:
                raise ValueError(f"Server '{self.name}': sse transport requires 'url'")
            return StreamableHttpTransport(
                url=self.config.url,
                headers=self.config.headers,
            )
        else:
            # stdio
            if not self.config.command:
                raise ValueError(f"Server '{self.name}': stdio transport requires 'command'")
            cwd = self.config.cwd
            if cwd == "." or not cwd:
                cwd = _BACKEND_DIR
            # 确保子进程能 import backend 下的模块
            env = dict(self.config.env)
            python_path = env.get("PYTHONPATH", "")
            if _BACKEND_DIR not in python_path:
                env["PYTHONPATH"] = f"{_BACKEND_DIR}{os.pathsep}{python_path}".rstrip(os.pathsep)
            return StdioTransport(
                command=self.config.command,
                args=self.config.args or [],
                cwd=cwd,
                env=env,
                keep_alive=True,
            )

    async def initialize(self) -> bool:
        """初始化连接并获取工具列表

        Returns:
            True if healthy, False otherwise
        """
        try:
            self._client = FastMCPClient(self._transport)
            async with self._client:
                tool_list = await self._client.list_tools()
                self.tools = [
                    {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.inputSchema if hasattr(t, "inputSchema") else {},
                    }
                    for t in tool_list
                ]
            self.healthy = True
            self.last_error = None
            log.info(
                f"[MCPManager] Server '{self.name}' 已连接，"
                f"传输={self.config.transport}，工具数={len(self.tools)}"
            )
            return True
        except Exception as e:
            self.healthy = False
            self.last_error = str(e)
            log.error(f"[MCPManager] Server '{self.name}' 连接失败: {e}")
            return False

    def get_tool_schemas(self) -> List[Dict[str, Any]]:
        """获取工具 schema（用于 LLM function calling）"""
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t.get("parameters", {}),
                }
            }
            for t in self.tools
        ]

    async def call_tool(self, tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """调用 Server 上的工具

        Returns:
            {"status": "success"/"error", "result": ..., "isError": bool}
        """
        try:
            async with self._client:
                result = await self._client.call_tool(tool_name, parameters)
                log.info(f"[MCPManager] Server '{self.name}' 工具 {tool_name} 调用成功")
                return _parse_call_result(result)
        except Exception as e:
            log.error(f"[MCPManager] Server '{self.name}' 工具 {tool_name} 调用失败: {e}")
            return {"status": "error", "result": None, "isError": True}

    async def health_check(self) -> bool:
        """简单健康检查：尝试获取工具列表"""
        try:
            async with self._client:
                await self._client.list_tools()
            self.healthy = True
            return True
        except Exception as e:
            self.healthy = False
            self.last_error = str(e)
            return False


def _parse_call_result(result) -> Dict[str, Any]:
    """解析 FastMCP CallToolResult，复用 MCPClient 的解析逻辑"""
    if hasattr(result, 'content') and result.content is not None:
        if isinstance(result.content, list):
            if not result.content:
                return {"status": "success", "result": None, "isError": False}
            first = result.content[0]
            if hasattr(first, 'text'):
                text = first.text
                try:
                    parsed = json.loads(text)
                    return {"status": "success", "result": parsed, "isError": False}
                except (json.JSONDecodeError, TypeError):
                    return {"status": "success", "result": text, "isError": False}
            return {"status": "success", "result": str(first), "isError": False}
        return {"status": "success", "result": str(result.content), "isError": False}
    return {"status": "success", "result": None, "isError": False}


class MCPManager:
    """MCP 多 Server 管理器

    用法:
        manager = MCPManager()
        await manager.initialize()
        tools = manager.get_all_tools()
        result = await manager.call_tool("tool_name", params)
    """

    DEFAULT_CONFIG_PATH = os.path.join(_BACKEND_DIR, "mcp_servers.json")

    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path or self.DEFAULT_CONFIG_PATH
        self.servers: Dict[str, ServerConnection] = {}
        self._tool_index: Dict[str, str] = {}  # tool_name -> server_name

    async def initialize(self):
        """加载配置并初始化所有启用的 Server"""
        config = load_mcp_config(self.config_path)
        if not config.servers:
            log.warning(f"[MCPManager] 配置文件 {self.config_path} 中没有定义 Server")
            return

        for name, server_config in config.servers.items():
            if server_config.disabled:
                log.info(f"[MCPManager] Server '{name}' 已禁用，跳过")
                continue
            try:
                conn = ServerConnection(name, server_config)
                success = await conn.initialize()
                if success:
                    self.servers[name] = conn
                    for tool in conn.tools:
                        self._tool_index[tool["name"]] = name
            except Exception as e:
                log.error(f"[MCPManager] Server '{name}' 初始化异常: {e}")

        total_tools = sum(len(s.tools) for s in self.servers.values() if s.healthy)
        log.info(
            f"[MCPManager] 初始化完成: {len(self.servers)} 个 Server 就绪, "
            f"共 {total_tools} 个工具"
        )

    def get_all_tools(self) -> List[Dict[str, Any]]:
        """聚合所有健康 Server 的工具 schema，供 LLM function calling"""
        tools = []
        for name, conn in self.servers.items():
            if conn.healthy:
                tools.extend(conn.get_tool_schemas())
        return tools

    async def call_tool(self, tool_name: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """按工具名路由到对应 Server 执行

        内置工具（rag_retrieve/web_search/crawl_url）直接本地调用，
        避免 Windows 下 FastMCP stdio 传输在长时间 async 操作中卡死的问题。
        """
        # 内置工具本地调用
        if tool_name == "rag_retrieve":
            from mcp_server.game_server import rag_retrieve
            result = await rag_retrieve(**parameters)
            return {"status": "success", "result": result, "isError": False}
        if tool_name == "web_search":
            from mcp_server.game_server import web_search
            result = await web_search(**parameters)
            return {"status": "success", "result": result, "isError": False}
        if tool_name == "crawl_url":
            from mcp_server.game_server import crawl_url
            result = await crawl_url(**parameters)
            return {"status": "success", "result": result, "isError": False}

        # 外部工具通过 MCP 调用
        server_name = self._tool_index.get(tool_name)
        if not server_name:
            log.error(f"[MCPManager] 工具 '{tool_name}' 未在任何已连接的 Server 中找到")
            return {"status": "error", "result": None, "isError": True}
        return await self.servers[server_name].call_tool(tool_name, parameters)

    async def execute_tool_calls(self, tool_calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """批量执行工具调用（兼容现有 MCPToolExecutor 接口）

        Args:
            tool_calls: LLM 返回的工具调用列表
                [{"id": "", "function": {"name": "", "arguments": ""}}]

        Returns:
            [{"tool_call_id": "", "tool_name": "", "content": "", "isError": False}]
        """
        results = []
        for tc in tool_calls:
            func = tc.get("function", {})
            tool_name = func.get("name", "")
            try:
                args = json.loads(func.get("arguments", "{}"))
            except json.JSONDecodeError:
                args = {}

            result = await self.call_tool(tool_name, args)
            tool_result = result.get("result")
            if tool_result is None:
                result_text = ""
            elif isinstance(tool_result, str):
                result_text = tool_result
            else:
                result_text = json.dumps(tool_result, ensure_ascii=False)

            results.append({
                "tool_call_id": tc.get("id", ""),
                "tool_name": tool_name,
                "content": result_text,
                "isError": result.get("isError", False),
            })
        return results

    async def health_check_all(self) -> Dict[str, bool]:
        """对所有 Server 执行健康检查，返回各 Server 状态"""
        results = {}
        for name, conn in self.servers.items():
            healthy = await conn.health_check()
            results[name] = healthy
            if not healthy:
                # 如果 Server 掉线，从其 _tool_index 中移除相关工具
                for tool in list(conn.tools):
                    if self._tool_index.get(tool["name"]) == name:
                        self._tool_index.pop(tool["name"], None)
                log.warning(f"[MCPManager] Server '{name}' 健康检查失败，已移出工具列表")
        return results

    def get_server_status(self) -> List[Dict[str, Any]]:
        """获取所有 Server 状态（供管理后台使用）"""
        return [
            {
                "name": name,
                "healthy": conn.healthy,
                "transport": conn.config.transport,
                "tool_count": len(conn.tools),
                "last_error": conn.last_error,
                "disabled": conn.config.disabled,
            }
            for name, conn in self.servers.items()
        ]


# 全局 MCPManager 实例
_mcp_manager: Optional[MCPManager] = None


async def get_mcp_manager(config_path: Optional[str] = None) -> MCPManager:
    """获取全局 MCPManager 实例（懒加载）"""
    global _mcp_manager
    if _mcp_manager is None:
        _mcp_manager = MCPManager(config_path)
        await _mcp_manager.initialize()
    return _mcp_manager
