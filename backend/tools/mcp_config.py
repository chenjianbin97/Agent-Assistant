"""
MCP Server 配置模型
"""
import json
from typing import Dict, List, Optional
from pydantic import BaseModel
from core.logging import log


class ServerConfig(BaseModel):
    """单个 MCP Server 配置"""

    transport: str = "stdio"  # "stdio" | "sse"
    command: Optional[str] = None
    args: List[str] = []
    env: Dict[str, str] = {}
    cwd: Optional[str] = None
    url: Optional[str] = None
    headers: Dict[str, str] = {}
    disabled: bool = False


class MCPServersConfig(BaseModel):
    """MCP Servers 总配置"""

    servers: Dict[str, ServerConfig] = {}


def load_mcp_config(config_path: str) -> MCPServersConfig:
    """从 JSON 文件加载 MCP Server 配置"""
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return MCPServersConfig(**data)
    except FileNotFoundError:
        log.warning(f"[MCP Config] 配置文件不存在: {config_path}，返回空配置")
        return MCPServersConfig()
    except Exception as e:
        log.error(f"[MCP Config] 加载配置失败: {e}")
        return MCPServersConfig()
