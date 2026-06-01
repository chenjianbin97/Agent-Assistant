"""
Conversation service.
"""
import uuid
from typing import Optional, List
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, delete, text
from core.exceptions import NotFoundError
from core.logging import log
from models import Conversation, Message, ConversationSummary
from schemas import ConversationCreate
from .message import ConversationMessage


class ConversationService:
    """Conversation service."""

    @staticmethod
    async def get_conversation_by_id(
        db: AsyncSession, conversation_id: str
    ) -> Optional[Conversation]:
        """Get conversation by ID."""
        result = await db.execute(
            select(Conversation).where(Conversation.id == conversation_id)
        )
        return result.scalar_one_or_none()

    @classmethod
    async def create_conversation(
        cls, db: AsyncSession, user_id: str, data: ConversationCreate
    ) -> Conversation:
        """Create new conversation."""
        conversation = Conversation(
            id=str(uuid.uuid4()),
            user_id=user_id,
            title=data.title or "New Conversation",
            model_id=data.model_id,
        )

        db.add(conversation)
        await db.commit()
        await db.refresh(conversation)

        log.info(f"Created conversation: {conversation.id}")
        return conversation

    @classmethod
    async def get_conversations(
        cls,
        db: AsyncSession,
        user_id: str,
        skip: int = 0,
        limit: int = 100,
        status: str = "active",
    ) -> List[Conversation]:
        """Get user conversations."""
        result = await db.execute(
            select(Conversation)
            .where(
                and_(
                    Conversation.user_id == user_id,
                    Conversation.status == status,
                )
            )
            .order_by(desc(Conversation.last_message_at))
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()

    @classmethod
    async def add_message(
        cls,
        db: AsyncSession,
        conversation_id: str,
        data: ConversationMessage,
    ) -> Message:
        """Add message to conversation."""

        conversation = await cls.get_conversation_by_id(db, conversation_id)
        if not conversation:
            raise NotFoundError("Conversation not found")

        message = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role=data.role,
            content=data.content or "",
            message_metadata=data.metadata,
            references=data.metadata.get("references") if data.metadata else None,
        )

        db.add(message)
        await db.flush()  # 确保立即写入

        # Update conversation
        conversation.message_count += 1
        conversation.last_message_at = datetime.utcnow()

        # Update title with first user message if still default
        if conversation.title in (None, "New Conversation", ""):
            if data.role == "user":
                content = data.content or ""
                conversation.title = content[:30] + ("..." if len(content) > 30 else "")

        await db.commit()
        await db.refresh(message)

        return message

    @classmethod
    async def generate_title(
        cls,
        db: AsyncSession,
        conversation_id: str,
        first_message: str,
    ) -> Optional[str]:
        """调用 LLM 生成对话标题。"""
        from services.llm import LLMService
        from schemas.llm import AgentMessage

        conversation = await cls.get_conversation_by_id(db, conversation_id)
        if not conversation:
            return None

        # 如果已有非默认标题，不覆盖
        if conversation.title and conversation.title not in (None, "", "New Conversation", "新对话"):
            return conversation.title

        try:
            llm = LLMService()
            response = await llm.chat_completion(
                messages=[
                    AgentMessage.system("你是一个对话标题生成助手。请用不超过12个字总结用户的问题，作为对话标题。只输出标题，不要有任何解释。"),
                    AgentMessage.user(f"用户问题：{first_message}\n\n请生成标题："),
                ],
                temperature=0.3,
                max_tokens=50,
            )
            title = response.content.strip().strip('"\'').strip()
            if title:
                conversation.title = title
                await db.commit()
                log.info(f"生成对话标题: {conversation_id} -> {title}")
                return title
        except Exception as e:
            log.error(f"生成标题失败: {e}")

        # 回退：截取前 30 字符
        fallback = (first_message or "")[:30] + ("..." if len(first_message or "") > 30 else "")
        conversation.title = fallback
        await db.commit()
        return fallback

    @classmethod
    async def get_conversation_messages(
        cls,
        db: AsyncSession,
        conversation_id: str,
        limit: int = 20,
        skip: int = 0,
        order: str = "asc",
    ) -> List[Message]:
        """Get messages for a conversation."""
        order_clause = Message.created_at.asc() if order == "asc" else Message.created_at.desc()
        result = await db.execute(
            select(Message)
            .where(
                and_(
                    Message.conversation_id == conversation_id,
                    Message.role != "tool",
                )
            )
            .order_by(order_clause)
            .offset(skip)
            .limit(limit)
        )
        messages = result.scalars().all()
        return list(messages)

    @classmethod
    async def save_conversation_summary(
        cls,
        db: AsyncSession,
        conversation_id: str,
        summary_data: dict,
    ) -> ConversationSummary:
        """保存或更新对话摘要"""
        result = await db.execute(
            select(ConversationSummary).where(
                ConversationSummary.conversation_id == conversation_id
            )
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.summary = summary_data.get("summary", "")
            existing.key_points = summary_data.get("key_points", [])
            existing.entities = summary_data.get("entities", [])
            existing.updated_at = datetime.utcnow()
            summary = existing
            log.info(f"Updated conversation summary: {conversation_id}")
        else:
            summary = ConversationSummary(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                summary=summary_data.get("summary", ""),
                key_points=summary_data.get("key_points", []),
                entities=summary_data.get("entities", []),
            )
            db.add(summary)
            log.info(f"Created conversation summary: {conversation_id}")

        await db.commit()
        await db.refresh(summary)
        return summary

    @classmethod
    async def get_conversation_summary(
        cls,
        db: AsyncSession,
        conversation_id: str,
    ) -> Optional[ConversationSummary]:
        """获取对话摘要"""
        result = await db.execute(
            select(ConversationSummary).where(
                ConversationSummary.conversation_id == conversation_id
            )
        )
        return result.scalar_one_or_none()

    @classmethod
    async def get_pending_messages(
        cls,
        db: AsyncSession,
        conversation_id: str,
    ) -> List["Message"]:
        """获取状态为 pending 的消息"""
        result = await db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        all_messages = list(result.scalars().all())
        return [m for m in all_messages if (m.message_metadata or {}).get("status") == "pending"]

    @classmethod
    async def delete_pending_messages(
        cls,
        db: AsyncSession,
        conversation_id: str,
    ):
        """删除状态为 pending 的消息"""
        stmt = delete(Message).where(
            and_(
                Message.conversation_id == conversation_id,
                text("message_metadata->>'status' = 'pending'")
            )
        )
        result = await db.execute(stmt)
        await db.commit()
        log.info(f"[DB] 删除 pending 消息: conversation={conversation_id}, affected_rows={result.rowcount}")

    @classmethod
    async def update_message_status(
        cls,
        db: AsyncSession,
        message_id: str,
        status: str,
    ):
        """更新消息状态"""
        result = await db.execute(
            select(Message).where(Message.id == message_id)
        )
        message = result.scalar_one_or_none()

        if not message:
            log.warning(f"[DB] 更新消息状态失败：消息不存在 message_id={message_id}")
            return

        if message.message_metadata is None:
            message.message_metadata = {}
        message.message_metadata["status"] = status

        await db.commit()
        log.info(f"[DB] 更新消息状态：message_id={message_id}, status={status}")

    @classmethod
    async def get_compressed_messages(
        cls,
        db: AsyncSession,
        conversation_id: str,
    ) -> List["Message"]:
        """获取状态为 compressed 的消息"""
        stmt = select(Message).where(
            and_(
                Message.conversation_id == conversation_id,
                text("message_metadata->>'status' = 'compressed'")
            )
        ).order_by(Message.created_at.asc())

        result = await db.execute(stmt)
        return list(result.scalars().all())
