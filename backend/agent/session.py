"""
AgentSession - OpenClaw 式对话会话管理

职责：作为 LLM 交互历史的唯一来源，持久化到 JSONL 文件。
包含智能上下文压缩：结构化事实 + 滑动窗口。
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone
import json
import logging

from schemas.llm import AgentMessage, MessageRole, ToolCall, MemoryEntry, TodoEntry, CompressedMemory
from tools.prompts import PromptService

log = logging.getLogger(__name__)


class AgentSession:
    """有状态的对话会话，完整记录所有 LLM 交互到 JSONL 文件"""

    SESSION_DIR = Path(__file__).resolve().parent.parent.parent.parent / "sessions"

    # 上下文预算
    MAX_CONTEXT_TOKENS = 120000
    CONTEXT_WARNING_TOKENS = 80000
    RECENT_TURNS = 3

    def __init__(self, conversation_id: Optional[str] = None):
        self.conversation_id = conversation_id
        self.SESSION_DIR.mkdir(parents=True, exist_ok=True)

        self.messages: List[AgentMessage] = []
        self.memory: CompressedMemory = CompressedMemory()

        if conversation_id:
            self._load()

    def _filepath(self) -> Path:
        return self.SESSION_DIR / f"{self.conversation_id}.jsonl"

    def _load(self):
        """从 JSONL 文件加载历史"""
        filepath = self._filepath()
        if not filepath.exists():
            return
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        data = json.loads(line)
                        msg = AgentMessage.from_dict(data)
                        # 恢复压缩记忆：第一条消息的 extra 中可能包含序列化的 CompressedMemory
                        if not self.memory.version and msg.extra.get("compressed_memory"):
                            mem_data = msg.extra["compressed_memory"]
                            self.memory = CompressedMemory(
                                facts=[MemoryEntry(**f) for f in mem_data.get("facts", [])],
                                todos=[TodoEntry(**t) for t in mem_data.get("todos", [])],
                                notes=[MemoryEntry(**n) for n in mem_data.get("notes", [])],
                                version=mem_data.get("version", 0),
                                compressed_at=mem_data.get("compressed_at", ""),
                                total_compressed_messages=mem_data.get("total_compressed_messages", 0),
                            )
                        self.messages.append(msg)
                    except (json.JSONDecodeError, ValueError, KeyError):
                        continue

    def _persist(self):
        """持久化到 JSONL 文件（整写，保证一致性）"""
        if not self.conversation_id:
            return
        filepath = self._filepath()
        self.SESSION_DIR.mkdir(parents=True, exist_ok=True)
        with open(filepath, "w", encoding="utf-8") as f:
            for msg in self.messages:
                f.write(json.dumps(msg.to_dict(), ensure_ascii=False, default=str) + "\n")

    def append(self, msg: AgentMessage):
        """添加消息（自动持久化）"""
        self.messages.append(msg)
        self._persist()

    def add_system(self, content: str):
        self.append(AgentMessage.system(content))

    def add_user(self, content: str, images: Optional[List] = None, image_id: Optional[str] = None):
        msg = AgentMessage.user(content, images=images)
        # 在 extra 中保存图片 URL 供前端渲染
        if images:
            ALLOWED_MIME_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp"}
            msg.extra["images"] = [
                {
                    "url": f"/api/v1/images/{image_id}.{ALLOWED_MIME_EXT.get(img.media_type, 'jpg')}" if image_id else None,
                    "media_type": img.media_type,
                }
                for img in images
            ]
        self.append(msg)

    def add_assistant(
        self,
        content: str = "",
        reasoning: Optional[str] = None,
        tool_calls: Optional[List[ToolCall]] = None,
        model: Optional[str] = None,
        usage: Optional[Dict[str, Any]] = None,
    ):
        self.append(AgentMessage.assistant(
            content=content,
            reasoning=reasoning,
            tool_calls=tool_calls,
            model=model,
            usage=usage,
        ))

    def add_tool(
        self,
        content: str,
        tool_call_id: str,
        tool_name: str = "",
        is_error: bool = False,
        duration_ms: Optional[int] = None,
    ):
        msg = AgentMessage.tool(
            content=content,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            is_error=is_error,
        )
        if duration_ms is not None:
            msg.extra["duration_ms"] = duration_ms
        self.append(msg)

    def estimated_tokens(self) -> int:
        """粗略估算当前 messages 的 token 数"""
        total = 0
        for msg in self.messages:
            total += len(msg.content) // 2
            if msg.tool_calls:
                total += 200
        return total

    def get_for_llm(self, system_prompt: Optional[str] = None) -> List[AgentMessage]:
        """返回给 LLM 的精简消息列表。

        与 _build_messages 不同，此方法产出干净的 AgentMessage 列表（不含 metadata），
        可用于需要 provider-agnostic 消息列表的场景。
        """
        result: List[AgentMessage] = []
        if system_prompt:
            result.append(AgentMessage.system(system_prompt))

        for msg in self.messages:
            if msg.role == MessageRole.SYSTEM:
                continue
            clean = AgentMessage(
                role=msg.role,
                content=msg.content,
                tool_calls=msg.tool_calls,
                tool_call_id=msg.tool_call_id,
                reasoning=msg.reasoning,
                images=msg.images,
            )
            result.append(clean)
        return result

    def get_messages_for_frontend(self) -> List[Dict[str, Any]]:
        """返回给前端展示的消息列表（过滤 tool 和 tool_calls）"""
        result = []
        for msg in self.messages:
            if msg.role == MessageRole.TOOL:
                continue
            if msg.role == MessageRole.ASSISTANT and msg.tool_calls:
                continue
            if msg.role == MessageRole.SYSTEM:
                continue
            item = {
                "id": f"{self.conversation_id}_{len(result)}",
                "role": msg.role.value,
                "content": msg.content or "",
                "created_at": msg.extra.get("timestamp", datetime.utcnow().isoformat()),
                "references": msg.extra.get("references"),
            }
            # 新增：包含图片信息供前端渲染
            if msg.images:
                item["images"] = [
                    {"media_type": img.media_type} for img in msg.images
                ]
            elif msg.extra.get("images"):
                item["images"] = msg.extra["images"]
            result.append(item)
        return result

    def get_turns(self) -> dict:
        """Group messages into turns (user question + assistant + tool -> final answer).

        Returns:
            {"turns": [...], "summary": {...}} or {"turns": [], "summary": None}
        """
        turns: list = []
        current_turn: dict | None = None
        assistant_count = 0

        for msg in self.messages:
            if msg.role == MessageRole.USER:
                if current_turn:
                    turns.append(current_turn)
                current_turn = {"user_message": msg.content, "interactions": []}
                assistant_count = 0
                continue

            if current_turn is None:
                continue

            if msg.role == MessageRole.ASSISTANT:
                assistant_count += 1
                interaction = {
                    "type": "assistant",
                    "round": assistant_count,
                    "model": msg.model or "",
                    "content": msg.content or "",
                    "reasoning": msg.reasoning,
                    "tool_calls": [
                        {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                        for tc in (msg.tool_calls or [])
                    ],
                    "usage": msg.usage or {},
                    "duration_ms": msg.extra.get("duration_ms", 0),
                }
                current_turn["interactions"].append(interaction)

            elif msg.role == MessageRole.TOOL:
                content = msg.content or ""
                truncated = len(content) > 2000
                current_turn["interactions"].append({
                    "type": "tool_result",
                    "tool_name": msg.tool_name or "",
                    "tool_call_id": msg.tool_call_id or "",
                    "content": content[:2000] if truncated else content,
                    "content_truncated": truncated,
                    "is_error": msg.is_error,
                    "summary": self._summarize_for_trace(content, msg.is_error),
                })

        if current_turn:
            turns.append(current_turn)

        if not turns:
            return {"turns": [], "summary": None}

        return self._finalize_turns(turns)

    @staticmethod
    def _finalize_turns(turns: list) -> dict:
        """Compute per-turn stats and global summary."""
        all_models: set = set()
        total_llm = 0
        total_tool = 0
        total_tokens = 0
        total_ms = 0

        for t in turns:
            llm_calls = 0
            tool_calls = 0
            tokens = 0
            ms = 0
            for ix in t["interactions"]:
                if ix["type"] == "assistant":
                    llm_calls += 1
                    tokens += ix["usage"].get("total_tokens", 0)
                    ms += ix.get("duration_ms", 0)
                    if ix["model"]:
                        all_models.add(ix["model"])
                elif ix["type"] == "tool_result":
                    tool_calls += 1
            t["stats"] = {
                "llm_calls": llm_calls,
                "tool_calls": tool_calls,
                "tokens": tokens,
                "duration_ms": ms,
            }
            total_llm += llm_calls
            total_tool += tool_calls
            total_tokens += tokens
            total_ms += ms

        return {
            "turns": turns,
            "summary": {
                "total_turns": len(turns),
                "total_llm_calls": total_llm,
                "total_tool_calls": total_tool,
                "total_tokens": total_tokens,
                "total_duration_ms": total_ms,
                "models_used": sorted(all_models),
            },
        }

    @staticmethod
    def _summarize_for_trace(content: str, is_error: bool) -> str:
        """Generate human-readable summary for tool results."""
        if is_error:
            return f"执行失败: {content[:200]}"
        try:
            data = json.loads(content)
            if isinstance(data, list):
                return f"返回 {len(data)} 条结果"
            if isinstance(data, dict):
                if "results" in data and isinstance(data["results"], list):
                    return f"返回 {len(data['results'])} 条结果"
                if "count" in data:
                    return f"返回 {data['count']} 条结果"
                if "success" in data:
                    return "执行成功" if data["success"] else "执行失败"
        except Exception:
            pass
        text = content.replace("\n", " ").strip()
        if len(text) > 120:
            return text[:120] + "..."
        return text or "执行完成"

    async def maybe_compress(self, llm) -> bool:
        """检查是否需要压缩，需要则执行。仅按 token 阈值触发。"""
        if self.estimated_tokens() < self.CONTEXT_WARNING_TOKENS:
            return False

        await self.compress_old_turns(llm, keep_recent=self.RECENT_TURNS)
        return True

    async def compress_old_turns(self, llm, keep_recent: int = 3):
        """将早期对话压缩为结构化事实，合并到 self.memory，替换 messages。"""
        user_indices = [
            i for i, m in enumerate(self.messages)
            if m.role == MessageRole.USER
        ]

        if len(user_indices) <= keep_recent:
            return

        cutoff = user_indices[-keep_recent]
        old_messages = self.messages[:cutoff]

        log.info(f"[AgentSession] 压缩前 {cutoff} 条消息，保留最近 {keep_recent} 轮")

        compress_prompt = PromptService.get_prompt("compress")

        try:
            response = await llm.chat_completion(
                messages=[
                    AgentMessage.system(compress_prompt),
                    AgentMessage.user(json.dumps(
                        [m.to_openai_dict() for m in old_messages],
                        ensure_ascii=False
                    )),
                ],
                temperature=0.1,
                max_tokens=2000,
            )
            raw = self._extract_facts(response.content)
        except Exception as e:
            log.error(f"[AgentSession] LLM 事实提取失败: {e}，跳过本次压缩")
            return

        now = datetime.now(timezone.utc).isoformat()
        new_facts = [
            MemoryEntry(content=f.get("content", ""), confidence=f.get("confidence", 1.0),
                        first_seen=now, updated_at=now)
            for f in raw.get("facts", [])
        ]
        new_todos = [
            TodoEntry(content=t, status="open")
            for t in raw.get("todos", [])
        ]
        new_notes = [
            MemoryEntry(content=n, confidence=1.0, first_seen=now, updated_at=now)
            for n in raw.get("notes", [])
        ]

        merged_facts = await self._semantic_merge_facts(llm, new_facts)
        merged_todos = await self._semantic_merge_todos(llm, new_todos)
        merged_notes = (self.memory.notes + new_notes)[-20:]

        old_total = self.memory.total_compressed_messages
        self.memory = CompressedMemory(
            facts=merged_facts,
            todos=merged_todos,
            notes=merged_notes,
            version=self.memory.version + 1,
            compressed_at=now,
            total_compressed_messages=old_total + cutoff,
        )

        summary_text = self._format_facts_for_llm()
        summary_msg = AgentMessage.user(summary_text)
        summary_msg.extra["compressed_memory"] = {
            "facts": [{"content": f.content, "confidence": f.confidence,
                        "first_seen": f.first_seen, "updated_at": f.updated_at}
                      for f in self.memory.facts],
            "todos": [{"content": t.content, "status": t.status}
                      for t in self.memory.todos],
            "notes": [{"content": n.content, "confidence": n.confidence,
                        "first_seen": n.first_seen, "updated_at": n.updated_at}
                      for n in self.memory.notes],
            "version": self.memory.version,
            "compressed_at": self.memory.compressed_at,
            "total_compressed_messages": self.memory.total_compressed_messages,
        }
        self.messages = [summary_msg] + self.messages[cutoff:]

        self._persist()
        log.info(
            f"[AgentSession] 压缩完成：v{self.memory.version}, "
            f"{len(merged_facts)} facts, {len(merged_todos)} todos, "
            f"累计压缩 {self.memory.total_compressed_messages} 条消息"
        )

    def _extract_facts(self, content: str) -> Dict[str, Any]:
        """从 LLM 响应中提取结构化事实，返回原始 dict。"""
        content = content.strip()
        import re

        match = re.search(r'```(?:json)?\s*(\{.*\})\s*```', content, re.DOTALL)
        if match:
            return json.loads(match.group(1))

        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            return json.loads(content[start:end + 1])

        log.warning("[AgentSession] 无法从 LLM 响应提取 JSON，返回空")
        return {"facts": [], "todos": [], "notes": []}

    async def _semantic_merge_facts(self, llm, new_facts: List[MemoryEntry]) -> List[MemoryEntry]:
        existing = self.memory.facts
        if not existing:
            return new_facts
        if not new_facts:
            return existing

        merge_prompt = """合并以下两组事实，去除语义重复的条目。重复条目保留置信度更高的。

已有事实：
""" + "\n".join(f"- [{f.confidence}] {f.content}" for f in existing) + """

新事实：
""" + "\n".join(f"- [{f.confidence}] {f.content}" for f in new_facts) + """

输出 JSON 格式：{"merged": [{"content": "...", "confidence": 0.0}]}
只输出 JSON，不要其他文字。"""

        try:
            response = await llm.chat_completion(
                messages=[AgentMessage.user(merge_prompt)],
                temperature=0.1,
                max_tokens=2000,
            )
            raw = self._extract_facts(response.content)
            merged = raw.get("merged", [])
            now = datetime.now(timezone.utc).isoformat()
            return [
                MemoryEntry(content=m.get("content", ""), confidence=m.get("confidence", 1.0),
                            first_seen=m.get("first_seen", now), updated_at=now)
                for m in merged
            ]
        except Exception as e:
            log.error(f"[AgentSession] 语义合并失败: {e}，回退到追加模式")
            seen = {f.content for f in existing}
            result = list(existing)
            for f in new_facts:
                if f.content not in seen:
                    result.append(f)
                    seen.add(f.content)
            return result

    async def _semantic_merge_todos(self, llm, new_todos: List[TodoEntry]) -> List[TodoEntry]:
        existing_open = [t for t in self.memory.todos if t.status == "open"]
        existing_resolved = [t for t in self.memory.todos if t.status == "resolved"]

        if not existing_open and not new_todos:
            return self.memory.todos

        if not existing_open:
            return existing_resolved + new_todos

        merge_prompt = """合并以下两组待办事项，去除语义重复的条目。

已有待办：
""" + "\n".join(f"- {t.content}" for t in existing_open) + """

新待办：
""" + "\n".join(f"- {t.content}" for t in new_todos) + """

输出 JSON 格式：{"merged": ["待办1", "待办2"]}
只输出 JSON，不要其他文字。"""

        try:
            response = await llm.chat_completion(
                messages=[AgentMessage.user(merge_prompt)],
                temperature=0.1,
                max_tokens=1000,
            )
            raw = self._extract_facts(response.content)
            merged_contents = raw.get("merged", [])
            merged = [TodoEntry(content=c, status="open") for c in merged_contents]
            return existing_resolved + merged
        except Exception as e:
            log.error(f"[AgentSession] todos 合并失败: {e}，回退到追加模式")
            seen = {t.content for t in existing_open}
            result = list(self.memory.todos)
            for t in new_todos:
                if t.content not in seen:
                    result.append(t)
                    seen.add(t.content)
            return result

    def _format_facts_for_llm(self) -> str:
        """将 CompressedMemory 格式化为给 LLM 读的摘要文本。"""
        lines = ["【历史对话摘要】"]

        if self.memory.facts:
            lines.append("已知事实：")
            for fact in self.memory.facts:
                marker = "✓" if fact.confidence > 0.8 else "~"
                lines.append(f"{marker} {fact.content}")

        if self.memory.todos:
            open_todos = [t for t in self.memory.todos if t.status == "open"]
            if open_todos:
                lines.append("\n待办事项：")
                for todo in open_todos:
                    lines.append(f"• {todo.content}")

        if self.memory.notes:
            lines.append("\n其他备注：")
            for note in self.memory.notes:
                lines.append(f"• {note.content}")

        return "\n".join(lines)

    @property
    def message_count(self) -> int:
        return len(self.messages)

    @property
    def last_assistant_message(self) -> Optional[AgentMessage]:
        """获取最后一条 assistant 消息"""
        for msg in reversed(self.messages):
            if msg.role == MessageRole.ASSISTANT:
                return msg
        return None

    def clear(self):
        """清空会话"""
        self.messages = []
        self._persist()
