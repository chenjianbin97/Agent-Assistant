"""
Provider-agnostic message types for LLM interactions.

Business code constructs AgentMessages and receives LLMResponses.
LLMService handles all conversion to/from OpenAI, Anthropic, or other provider formats.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional
from enum import Enum


class MessageRole(str, Enum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


@dataclass
class ToolCall:
    """工具调用，参数始终为解析后的 dict."""

    id: str
    name: str
    arguments: Dict[str, Any]

    def to_openai_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "type": "function",
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments, ensure_ascii=False),
            },
        }

    @classmethod
    def from_openai_dict(cls, data: Dict[str, Any]) -> "ToolCall":
        func = data.get("function", {})
        raw_args = func.get("arguments", "{}")
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args)
            except Exception:
                args = {"raw": raw_args}
        else:
            args = raw_args or {}
        return cls(
            id=data.get("id", ""),
            name=func.get("name", ""),
            arguments=args,
        )

@dataclass
class ImageContent:
    """图片内容，用于多模态消息。"""
    base64: str          # 纯 base64 数据（不含 data: URL 前缀）
    media_type: str      # "image/jpeg" | "image/png" | "image/gif" | "image/webp"


@dataclass
class AgentMessage:
    """Provider-agnostic message for LLM interactions.

    Business code constructs these directly without knowing about OpenAI/Anthropic.
    """

    role: MessageRole
    content: str = ""
    tool_calls: List[ToolCall] = field(default_factory=list)
    reasoning: Optional[str] = None
    tool_call_id: Optional[str] = None
    tool_name: Optional[str] = None
    is_error: bool = False
    images: Optional[List[ImageContent]] = None  # 新增：多模态图片
    # 元数据（不参与 LLM API 调用）
    model: Optional[str] = None
    usage: Optional[Dict[str, Any]] = None
    extra: Dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Factory methods
    # ------------------------------------------------------------------

    @classmethod
    def system(cls, content: str) -> "AgentMessage":
        return cls(role=MessageRole.SYSTEM, content=content)

    @classmethod
    def user(cls, content: str, images: Optional[List[ImageContent]] = None) -> "AgentMessage":
        return cls(role=MessageRole.USER, content=content, images=images)

    @classmethod
    def assistant(
        cls,
        content: str = "",
        reasoning: Optional[str] = None,
        tool_calls: Optional[List[ToolCall]] = None,
        model: Optional[str] = None,
        usage: Optional[Dict[str, Any]] = None,
    ) -> "AgentMessage":
        return cls(
            role=MessageRole.ASSISTANT,
            content=content,
            reasoning=reasoning,
            tool_calls=tool_calls or [],
            model=model,
            usage=usage,
        )

    @classmethod
    def tool(
        cls,
        content: str,
        tool_call_id: str,
        tool_name: str = "",
        is_error: bool = False,
    ) -> "AgentMessage":
        return cls(
            role=MessageRole.TOOL,
            content=content,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            is_error=is_error,
        )

    @classmethod
    def from_openai_dict(cls, data: Dict[str, Any]) -> "AgentMessage":
        role = MessageRole(data.get("role", "user"))
        msg = cls(role=role, content=data.get("content", "") or "")

        if role == MessageRole.ASSISTANT:
            if data.get("tool_calls"):
                msg.tool_calls = [ToolCall.from_openai_dict(tc) for tc in data["tool_calls"]]
            msg.reasoning = data.get("reasoning_content") or data.get("reasoning")
            msg.model = data.get("model")
            msg.usage = data.get("usage")

        elif role == MessageRole.TOOL:
            msg.tool_call_id = data.get("tool_call_id")
            msg.tool_name = data.get("tool_name")
            msg.is_error = data.get("is_error", False)

        msg.extra = {k: v for k, v in data.items() if k not in {
            "role", "content", "tool_calls", "reasoning", "reasoning_content",
            "tool_call_id", "tool_name", "is_error", "model", "usage",
        }}
        return msg

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to plain dict for JSONL persistence."""
        d = asdict(self)
        # Enum 序列化为字符串
        d["role"] = self.role.value
        # ImageContent objects -> plain dicts
        if self.images:
            d["images"] = [{"base64": img.base64, "media_type": img.media_type} for img in self.images]
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AgentMessage":
        """Deserialize from plain dict (JSONL loading).

        Handles both new AgentMessage format and legacy OpenAI dict format.
        """
        role = MessageRole(data.get("role", "user"))
        tool_calls = data.get("tool_calls", [])
        tc_list = []
        for tc in tool_calls:
            if isinstance(tc, dict):
                if "function" in tc:
                    # Legacy OpenAI format
                    tc_list.append(ToolCall.from_openai_dict(tc))
                else:
                    # New AgentMessage format
                    tc_list.append(ToolCall(**tc))
            else:
                tc_list.append(tc)
        images = None
        raw_images = data.get("images")
        if raw_images:
            images = [ImageContent(**img) for img in raw_images]
        return cls(
            role=role,
            content=data.get("content", "") or "",
            tool_calls=tc_list,
            reasoning=data.get("reasoning"),
            tool_call_id=data.get("tool_call_id"),
            tool_name=data.get("tool_name"),
            is_error=data.get("is_error", False),
            images=images,
            model=data.get("model"),
            usage=data.get("usage"),
            extra=data.get("extra", {}),
        )


@dataclass
class LLMResponse:
    """Unified LLM response, provider-agnostic."""

    content: str = ""
    reasoning: Optional[str] = None
    tool_calls: List[ToolCall] = field(default_factory=list)
    model: Optional[str] = None
    usage: Dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


@dataclass
class MemoryEntry:
    """单条记忆条目 — 用于 facts 和 notes"""
    content: str
    confidence: float = 1.0
    first_seen: str = ""
    updated_at: str = ""


@dataclass
class TodoEntry:
    """待办条目"""
    content: str
    status: str = "open"  # "open" | "resolved"


@dataclass
class CompressedMemory:
    """压缩记忆 — AgentSession 的结构化记忆存储"""
    facts: List[MemoryEntry] = field(default_factory=list)
    todos: List[TodoEntry] = field(default_factory=list)
    notes: List[MemoryEntry] = field(default_factory=list)
    version: int = 0
    compressed_at: str = ""
    total_compressed_messages: int = 0

