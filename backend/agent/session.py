"""
AgentSession - OpenClaw 式对话会话管理

职责：作为 LLM 交互历史的唯一来源，持久化到 JSONL 文件。
包含智能上下文压缩：结构化事实 + 滑动窗口。
"""
from pathlib import Path
from typing import List, Dict, Any, Optional
from datetime import datetime
import json
import logging

from schemas.llm import AgentMessage, MessageRole, ToolCall

log = logging.getLogger(__name__)

COMPRESS_PROMPT = """请从以下对话历史中提取结构化事实。

输出 JSON 格式：
{
  "key_facts": [
    {"type": "fact_type", "content": "具体内容", "confidence": 0.0-1.0}
  ],
  "resolved_topics": ["已解决的话题"],
  "unresolved_intents": ["未完成的用户意图"]
}

事实类型建议：
- player_build: 玩家职业、等级、加点方向
- player_progress: 游戏进度、关卡、任务状态
- inventory: 拥有的装备、道具
- preference: 用户偏好（如喜欢近战、讨厌刷级）
- question: 用户提出的待解决问题
- bug_report: 提交的 Bug 信息
- other: 其他重要信息

规则：
1. 只提取事实，不要复述对话过程
2. 置信度越高表示信息越确定
3. 未完成的意图要保留，已解决的话题可以简要记录
"""


class AgentSession:
    """有状态的对话会话，完整记录所有 LLM 交互到 JSONL 文件"""

    SESSION_DIR = Path(__file__).resolve().parent.parent.parent.parent / "sessions"

    # 上下文预算
    MAX_CONTEXT_TOKENS = 6000
    CONTEXT_WARNING_TOKENS = 4500
    RECENT_TURNS = 3

    def __init__(self, conversation_id: Optional[str] = None):
        self.conversation_id = conversation_id
        self.SESSION_DIR.mkdir(parents=True, exist_ok=True)

        # 完整的 LLM 消息历史（AgentMessage 格式）
        self.messages: List[AgentMessage] = []

        # 从文件加载已有历史
        if conversation_id:
            self._load()

    def _filepath(self) -> Path:
        return self.SESSION_DIR / f"{self.conversation_id}.jsonl"

    def _facts_filepath(self) -> Path:
        return self.SESSION_DIR / f"{self.conversation_id}.facts.json"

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
                        self.messages.append(AgentMessage.from_dict(data))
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
        """返回给 LLM 的精选消息列表（去掉 timestamp 等 metadata）

        Args:
            system_prompt: 动态注入的系统提示词（模板渲染后的最新版本），
                          不持久化到 JSONL，每次发送时注入。
        """
        result: List[AgentMessage] = []
        if system_prompt:
            result.append(AgentMessage.system(system_prompt))

        for msg in self.messages:
            if msg.role == MessageRole.SYSTEM:
                # 只保留压缩摘要的 system 消息，过滤掉静态 system prompt
                if msg.extra.get("_source") == "compressed_facts":
                    result.append(AgentMessage.system(msg.content))
                continue
            # 返回干净的副本（不含 metadata）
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
        """检查是否需要压缩，需要则执行。返回是否执行了压缩。"""
        user_count = sum(1 for m in self.messages if m.role == MessageRole.USER)
        token_count = self.estimated_tokens()

        if user_count <= self.RECENT_TURNS and token_count < self.CONTEXT_WARNING_TOKENS:
            return False

        await self.compress_old_turns(llm, keep_recent=self.RECENT_TURNS)
        return True

    async def compress_old_turns(self, llm, keep_recent: int = 3):
        """将早期对话压缩为结构化事实"""
        user_indices = [
            i for i, m in enumerate(self.messages)
            if m.role == MessageRole.USER
        ]

        if len(user_indices) <= keep_recent:
            return

        cutoff = user_indices[-keep_recent]
        old_messages = self.messages[:cutoff]

        log.info(f"[AgentSession] 压缩前 {cutoff} 条消息，保留最近 {keep_recent} 轮")

        try:
            response = await llm.chat_completion(
                messages=[
                    AgentMessage.system(COMPRESS_PROMPT),
                    AgentMessage.user(json.dumps(
                        [m.to_openai_dict() for m in old_messages],
                        ensure_ascii=False
                    )),
                ],
                temperature=0.1,
                max_tokens=1000,
            )
            new_facts = self._extract_facts(response.content)
        except Exception as e:
            log.error(f"[AgentSession] LLM 事实提取失败: {e}")
            self.messages = self.messages[cutoff:]
            self._persist()
            return

        facts_file = self._facts_filepath()
        old_facts = []
        old_version = 0
        old_base_turns = 0
        old_resolved = []

        if facts_file.exists():
            try:
                old_data = json.loads(facts_file.read_text(encoding="utf-8"))
                old_facts = old_data.get("key_facts", [])
                old_version = old_data.get("version", 0)
                old_base_turns = old_data.get("base_turns", 0)
                old_resolved = old_data.get("resolved_topics", [])
            except Exception:
                pass

        merged_facts = self._merge_facts(old_facts, new_facts.get("key_facts", []))

        facts_data = {
            "version": old_version + 1,
            "compressed_at": datetime.utcnow().isoformat(),
            "base_turns": cutoff + old_base_turns,
            "key_facts": merged_facts,
            "resolved_topics": list(set(old_resolved + new_facts.get("resolved_topics", []))),
            "unresolved_intents": new_facts.get("unresolved_intents", []),
        }
        facts_file.write_text(
            json.dumps(facts_data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        fact_content = self._format_facts_for_llm(
            merged_facts, facts_data.get("unresolved_intents", [])
        )
        compressed_msg = AgentMessage.system(fact_content)
        compressed_msg.extra["_source"] = "compressed_facts"
        self.messages = [compressed_msg] + self.messages[cutoff:]

        self._persist()
        log.info(
            f"[AgentSession] 压缩完成：facts_v{facts_data['version']}, "
            f"{len(merged_facts)} 条事实，累计压缩 {facts_data['base_turns']} 条消息"
        )

    def _extract_facts(self, content: str) -> Dict[str, Any]:
        """从 LLM 响应中提取结构化事实"""
        content = content.strip()
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        import re
        match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if match:
            return json.loads(match.group(1))

        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            return json.loads(content[start:end + 1])

        log.warning("[AgentSession] 无法从 LLM 响应提取事实 JSON，返回空")
        return {"key_facts": [], "resolved_topics": [], "unresolved_intents": []}

    @staticmethod
    def _merge_facts(old_facts: List[Dict], new_facts: List[Dict]) -> List[Dict]:
        """合并两批事实：同 type 覆盖（置信度更高），不同 type 追加"""
        merged = {f["type"]: f for f in old_facts if "type" in f}

        for new_fact in new_facts:
            fact_type = new_fact.get("type")
            if not fact_type:
                continue
            if fact_type in merged:
                old_conf = merged[fact_type].get("confidence", 0)
                new_conf = new_fact.get("confidence", 0)
                if new_conf >= old_conf:
                    merged[fact_type] = new_fact
            else:
                merged[fact_type] = new_fact

        return list(merged.values())

    @staticmethod
    def _format_facts_for_llm(facts: List[Dict], unresolved: List[str]) -> str:
        """将结构化事实格式化为给 LLM 读的 system prompt"""
        lines = ["【历史事实摘要】"]
        for fact in facts:
            content = fact.get("content", "")
            conf = fact.get("confidence", 1.0)
            marker = "✓" if conf > 0.8 else "~"
            lines.append(f"{marker} {content}")
        if unresolved:
            lines.append("\n【待解决问题】")
            for intent in unresolved:
                lines.append(f"? {intent}")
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
