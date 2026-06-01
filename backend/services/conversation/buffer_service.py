"""
Conversation buffer service - in-memory buffering with compression.
消息立即持久化到 DB，内存只做缓存。
"""
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession

from core.logging import log
from .conversation_service import ConversationService
from .message import ConversationMessage
from ..llm import LLMService


class ConversationBuffer:
    """单条对话的内存缓冲"""
    def __init__(
        self,
        conversation_id: str,
        user_id: str = "",
        messages: List[ConversationMessage] = None,
        token_count: int = 0,
        last_update: datetime = None,
        summary: Dict = None,
    ):
        self.conversation_id = conversation_id
        self.user_id = user_id
        self.messages: List[ConversationMessage] = messages or []
        self.token_count = token_count
        self.last_update = last_update or datetime.utcnow()
        self.summary = summary


class BufferService:
    """内存缓冲服务（单例）

    设计原则：消息立即持久化到 DB，内存只做快速访问缓存。
    """

    MAX_HISTORY_TOKENS = 4000
    RECENT_TURNS = 2
    FLUSH_TIMEOUT = timedelta(minutes=30)

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._buffers = {}  # {conversation_id: ConversationBuffer}
        return cls._instance

    def _estimate_tokens(self, text: str) -> int:
        """粗略估算 token 数（中文约 2 字符 ≈ 1 token）"""
        return len(text) // 2

    def is_loaded(self, conversation_id: str) -> bool:
        """检查 buffer 是否已在内存中"""
        return conversation_id in self._buffers

    async def get_context(self, conversation_id: str, db: AsyncSession = None) -> List[Dict]:
        """获取对话上下文，供 _build_messages 使用

        优先从内存获取，内存没有则从 DB 加载。

        Returns:
            List[ConversationMessage] 消息列表
        """
        buffer = self._buffers.get(conversation_id)

        # 内存有消息，直接返回
        if buffer and buffer.messages:
            log.info(f"[Buffer] get_context: 内存命中, conversation={conversation_id}, messages={len(buffer.messages)}")
            return self._build_context_result(buffer)

        # 内存没有，从 DB 加载
        if db:
            await self.load_from_db(db, conversation_id)
            buffer = self._buffers.get(conversation_id)
            if buffer and buffer.messages:
                log.info(f"[Buffer] get_context: DB 加载, conversation={conversation_id}, messages={len(buffer.messages)}")
                return self._build_context_result(buffer)

        log.info(f"[Buffer] get_context: 无上下文, conversation={conversation_id}")
        return []

    def _build_context_result(self, buffer: ConversationBuffer) -> List[ConversationMessage]:
        """构建上下文结果"""
        result = []
        if buffer.summary:
            result.append(ConversationMessage(
                role="system",
                content=self._format_summary(buffer.summary),
            ))

        for msg in buffer.messages:
            result.append(msg)
        return result

    async def add_message(
        self,
        conversation_id: str,
        message: ConversationMessage,
        user_id: str = "",
        db: AsyncSession = None,
    ):
        """添加消息：立即持久化到 DB，内存缓存

        Args:
            conversation_id: 对话 ID
            message: 消息内容 (ConversationMessage)
            user_id: 用户 ID
            db: 数据库会话（用于同步写入）
        """
        # 同步写入 DB（立即持久化）
        if db:
            db_id = await self._save_message_to_db(db, conversation_id, message, status="pending")
            log.info(f"[Buffer] 消息已持久化: conversation={conversation_id}, db_id={db_id}")
        else:
            db_id = None
            log.warning(f"[Buffer] 未提供 db，消息未持久化: conversation={conversation_id}")

        # 写入内存 buffer
        if conversation_id not in self._buffers:
            self._buffers[conversation_id] = ConversationBuffer(
                conversation_id=conversation_id,
                user_id=user_id,
            )
        else:
            self._buffers[conversation_id].user_id = user_id

        buffer = self._buffers[conversation_id]

        # 清理 buffer 中旧的 pending 消息（跨请求残留）
        buffer.messages = [
            m for m in buffer.messages
            if (m.metadata or {}).get("status") != "pending"
        ]

        # 设置 db_id，确保 tool_calls 也写入 metadata（用于后续过滤）
        metadata = dict(message.metadata or {})
        if message.tool_calls:
            metadata["tool_calls"] = message.tool_calls
        if message.tool_call_id:
            metadata["tool_call_id"] = message.tool_call_id
        metadata["db_id"] = db_id
        msg = ConversationMessage(
            role=message.role,
            content=message.content,
            tool_calls=message.tool_calls,
            tool_call_id=message.tool_call_id,
            metadata=metadata,
        )
        buffer.messages.append(msg)
        buffer.token_count += self._estimate_tokens(msg.content)
        buffer.last_update = datetime.utcnow()

    async def check_and_compress(self, conversation_id: str, db: AsyncSession):
        """检查是否需要压缩，触发则执行

        增量压缩：旧摘要 + messages_to_compress → 新摘要
        压缩后的消息状态更新为 compressed
        """
        buffer = self._buffers.get(conversation_id)
        if not buffer:
            return

        if buffer.token_count <= self.MAX_HISTORY_TOKENS:
            return

        # 待压缩 = 除最近2轮外的所有消息
        messages_to_compress = buffer.messages[:-self.RECENT_TURNS * 2] if len(buffer.messages) > self.RECENT_TURNS * 2 else []
        if not messages_to_compress:
            return

        # 构建压缩输入
        compress_input = []
        if buffer.summary:
            compress_input.append({"role": "assistant", "content": f"【历史摘要】{buffer.summary['summary']}"})
        for msg in messages_to_compress:
            compress_input.append(msg.to_llm_dict())

        # 生成新摘要
        llm_service = LLMService()
        summary_result = await llm_service.summarize_conversation(compress_input)

        # 更新 DB 中消息状态：pending → compressed
        for msg in messages_to_compress:
            db_id = msg.get_db_id()
            if db_id and db:
                await ConversationService.update_message_status(db, db_id, status="compressed")

        # 保存摘要（覆盖旧摘要）
        await ConversationService.save_conversation_summary(
            db, conversation_id, summary_result
        )

        # 更新内存：移除已压缩的消息
        buffer.messages = buffer.messages[len(messages_to_compress):]
        buffer.summary = summary_result
        buffer.token_count = sum(self._estimate_tokens(m.content) for m in buffer.messages)

        log.info(f"[Buffer] 压缩完成：压缩 {len(messages_to_compress)} 条，剩余 {len(buffer.messages)} 条")

    async def flush_to_db(self, db: AsyncSession, conversation_id: str):
        """将 buffer 刷到 DB（status=pending）并清空 buffer

        注意：由于现在 add_message 已立即持久化，此方法基本不需要了。
        保留用于兼容或特殊情况。
        """
        buffer = self._buffers.get(conversation_id)
        if not buffer or not buffer.messages:
            return

        for msg in buffer.messages:
            db_id = msg.get_db_id()
            if db_id is None and db:
                # 只保存没有 db_id 的消息（即未持久化的）
                await self._save_message_to_db(db, conversation_id, msg, status="pending")

        count = len(buffer.messages)
        # 清空 buffer（但不删除已持久化的消息）
        self._buffers[conversation_id] = ConversationBuffer(conversation_id=conversation_id)
        log.info(f"[Buffer] flush 完成：{count} 条消息（已持久化的保留在 DB）")

    async def flush_user_buffers(self, db: AsyncSession, user_id: str):
        """将指定用户的所有 buffer 刷到 DB

        注意：由于 add_message 已立即持久化，此方法保留用于清理内存。
        """
        flushed = 0
        for conv_id, buffer in list(self._buffers.items()):
            if buffer.user_id == user_id and buffer.messages:
                count = len(buffer.messages)
                self._buffers[conv_id] = ConversationBuffer(conversation_id=conv_id)
                flushed += count
                log.info(f"[Buffer] 清空用户 buffer：conversation={conv_id}, {count} 条消息")
        if flushed:
            log.info(f"[Buffer] 清空用户 {user_id} buffer 完成：共 {flushed} 条消息")

    async def load_from_db(self, db: AsyncSession, conversation_id: str):
        """从 DB 加载消息到内存

        加载顺序：compressed 消息（旧的、被压缩的）+ pending 消息（新的、未压缩的）
        """
        # 加载 compressed 消息
        compressed = await ConversationService.get_compressed_messages(db, conversation_id)
        # 加载 pending 消息
        pending = await ConversationService.get_pending_messages(db, conversation_id)

        log.info(f"[Buffer] load_from_db: conversation={conversation_id}, "
                 f"compressed count={len(compressed)}, pending count={len(pending)}, "
                 f"buffer exists={conversation_id in self._buffers}")

        buffer = self._buffers.get(conversation_id) or ConversationBuffer(conversation_id=conversation_id)

        # 先加载 compressed 消息（旧的）
        for msg in compressed:
            metadata = {"db_id": msg.id, "references": msg.references}
            if msg.message_metadata:
                # 去掉 status，避免被 add_message 的清理逻辑误删
                m = dict(msg.message_metadata)
                m.pop("status", None)
                metadata.update(m)
            buffer.messages.append(ConversationMessage(
                role=msg.role,
                content=msg.content,
                metadata=metadata,
            ))
            buffer.token_count += self._estimate_tokens(msg.content)

        # 再加载 pending 消息（新的）
        for msg in pending:
            metadata = {"db_id": msg.id, "references": msg.references}
            if msg.message_metadata:
                m = dict(msg.message_metadata)
                m.pop("status", None)
                metadata.update(m)
            buffer.messages.append(ConversationMessage(
                role=msg.role,
                content=msg.content,
                metadata=metadata,
            ))
            buffer.token_count += self._estimate_tokens(msg.content)

        # 加载摘要
        summary = await ConversationService.get_conversation_summary(db, conversation_id)
        if summary:
            buffer.summary = {
                "summary": summary.summary,
                "key_points": summary.key_points,
                "entities": summary.entities,
            }

        self._buffers[conversation_id] = buffer
        log.info(f"[Buffer] 加载完成：从 DB 加载 {len(compressed)} 条 compressed + {len(pending)} 条 pending，buffer 中共 {len(buffer.messages)} 条")

    async def should_flush(self, conversation_id: str) -> bool:
        """检查是否需要 flush（超时）"""
        buffer = self._buffers.get(conversation_id)
        if not buffer:
            return False
        return datetime.utcnow() - buffer.last_update > self.FLUSH_TIMEOUT

    async def _save_message_to_db(
        self,
        db: AsyncSession,
        conversation_id: str,
        message: ConversationMessage,
        status: str,
    ) -> str:
        """保存单条消息到 DB，返回消息 ID"""
        # 在副本上设置 status，避免修改原始消息
        metadata = dict(message.metadata or {})
        metadata["status"] = status
        # 保存 tool_calls 到 metadata（ConversationMessage 的 tool_calls 字段不自动进入 metadata）
        if message.tool_calls:
            metadata["tool_calls"] = message.tool_calls
        # 如果有 tool_call_id 也保存
        if message.tool_call_id:
            metadata["tool_call_id"] = message.tool_call_id
        msg_to_save = ConversationMessage(
            role=message.role,
            content=message.content,
            tool_calls=message.tool_calls,
            tool_call_id=message.tool_call_id,
            metadata=metadata,
        )

        msg = await ConversationService.add_message(db, conversation_id, msg_to_save)
        return msg.id

    def _format_summary(self, summary: Dict) -> str:
        text = f"【对话摘要】\n{summary.get('summary', '')}\n\n【关键点】\n"
        key_points = summary.get("key_points", [])
        if key_points:
            text += "\n".join(f"- {p}" for p in key_points)
        else:
            text += "无"
        return text
