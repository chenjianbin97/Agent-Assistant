"""SystemToolBackend - built-in tools executed locally (no MCP overhead)."""
from typing import Any


_SYSTEM_TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "rag_retrieve",
            "description": "从企业知识库检索文档信息。参数：question(检索问题)、kb_id(知识库ID，可选)、doc_ids(文档ID列表，可选)、top_k(返回数量，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "检索问题，使用关键短语"},
                    "kb_id": {"type": "string", "description": "知识库ID（可选）"},
                    "doc_ids": {"type": "array", "items": {"type": "string"}, "description": "文档ID列表（可选）"},
                    "top_k": {"type": "integer", "default": 5, "description": "返回结果数量"},
                },
                "required": ["question"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "网络搜索。参数：query(搜索查询)、max_results(最大结果数，默认5)",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "搜索查询"},
                    "max_results": {"type": "integer", "default": 5},
                    "top_k": {"type": "integer", "description": "返回给LLM的结果数（可选）"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crawl_url",
            "description": "抓取网页内容并存入知识库。参数：url(网页地址)、kb_id(目标知识库ID，可选)",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要抓取的网页地址"},
                    "kb_id": {"type": "string", "description": "目标知识库ID（可选，不指定则使用默认）"},
                },
                "required": ["url"],
            },
        },
    },
]

_SYSTEM_TOOL_NAMES = {"rag_retrieve", "web_search", "crawl_url"}


class SystemToolBackend:
    """内置工具后端 — 直接本地函数调用，不走 MCP 子进程。"""

    def supports(self, tool_name: str) -> bool:
        return tool_name in _SYSTEM_TOOL_NAMES

    async def get_tool_schemas(self) -> list[dict[str, Any]]:
        return _SYSTEM_TOOL_SCHEMAS

    async def execute(self, tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
        if tool_name == "rag_retrieve":
            from mcp_server.game_server import rag_retrieve
            result = await rag_retrieve(**args)
        elif tool_name == "web_search":
            from mcp_server.game_server import web_search
            result = await web_search(**args)
        elif tool_name == "crawl_url":
            from mcp_server.game_server import crawl_url
            result = await crawl_url(**args)
        else:
            return {"status": "error", "result": f"Unknown system tool: {tool_name}", "isError": True}
        return {"status": "success", "result": result, "isError": False}
