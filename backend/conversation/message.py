"""
Conversation message data structure.
"""
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field


@dataclass
class ConversationMessage:
    """对话消息数据结构

    提供统一的消息格式，支持转换为 LLM 所需的格式。

    Attributes:
        role: 角色 (user/assistant/system/tool)
        content: 消息内容
        tool_calls: 工具调用列表
        tool_call_id: 工具调用 ID (tool 消息专用)
        metadata: 元数据 (存储额外信息如 db_id, references 等)
    """

    role: str
    content: str = ""
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_call_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_llm_dict(self) -> Dict[str, Any]:
        """转换为 LLM 接受的格式

        Returns:
            LLM 消息格式字典
        """
        if self.role == "user":
            return {"role": "user", "content": self.content}

        elif self.role == "system":
            return {"role": "system", "content": self.content}

        elif self.role == "assistant":
            if self.tool_calls:
                return {
                    "role": "assistant",
                    "content": self.content or "",
                    "tool_calls": self.tool_calls,
                }
            return {"role": "assistant", "content": self.content or ""}

        elif self.role == "tool":
            return {
                "role": "tool",
                "tool_call_id": self.tool_call_id or "",
                "content": self.content,
            }

        else:
            return {"role": self.role, "content": self.content}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ConversationMessage":
        """从字典创建 ConversationMessage

        Args:
            data: 字典格式的消息数据

        Returns:
            ConversationMessage 实例
        """
        metadata = data.get("metadata") or {}
        return cls(
            role=data.get("role", "user"),
            content=data.get("content", ""),
            tool_calls=data.get("tool_calls") or metadata.get("tool_calls", []),
            tool_call_id=data.get("tool_call_id") or metadata.get("tool_call_id"),
            metadata=metadata,
        )

    def is_tool_message(self) -> bool:
        """是否为工具消息"""
        return self.role == "tool" or self.metadata.get("original_role") == "tool"

    def has_tool_calls(self) -> bool:
        """是否包含工具调用"""
        return bool(self.tool_calls) or bool(self.metadata.get("tool_calls"))

    def get_db_id(self) -> Optional[str]:
        """获取数据库 ID"""
        return self.metadata.get("db_id")

    def with_db_id(self, db_id: str) -> "ConversationMessage":
        """返回带 db_id 的新消息副本"""
        new_metadata = dict(self.metadata or {})
        new_metadata["db_id"] = db_id
        return ConversationMessage(
            role=self.role,
            content=self.content,
            tool_calls=self.tool_calls,
            tool_call_id=self.tool_call_id,
            metadata=new_metadata,
        )
