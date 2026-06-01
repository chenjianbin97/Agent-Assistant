"""
Conversation API routes.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.exceptions import NotFoundError
from schemas import (
    ConversationCreate,
    ConversationResponse,
    ConversationDetailResponse,
    MessageResponse,
)
from schemas.trace import TraceResponse
from schemas.user import UserResponse
from services import ConversationService
from services.agent.session import AgentSession
from .auth import get_current_user

router = APIRouter()


@router.get("", response_model=List[ConversationResponse])
async def list_conversations(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """List user conversations."""
    conversations = await ConversationService.get_conversations(
        db, current_user.id, skip=skip, limit=limit
    )
    return [ConversationResponse.model_validate(c) for c in conversations]


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    data: ConversationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Create new conversation."""
    conversation = await ConversationService.create_conversation(
        db, current_user.id, data
    )
    return ConversationResponse.model_validate(conversation)


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get conversation by ID with messages (from JSONL)."""
    conversation = await ConversationService.get_conversation_by_id(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    # 从 JSONL 读取消息
    session = AgentSession(conversation_id)
    frontend_messages = session.get_messages_for_frontend()

    message_responses = [
        MessageResponse(
            id=msg.get("id", ""),
            conversation_id=conversation_id,
            role=msg["role"],
            content=msg["content"],
            metadata={},
            references=msg.get("references"),
            created_at=msg.get("created_at"),
        )
        for msg in frontend_messages
    ]

    return ConversationDetailResponse(
        id=conversation.id,
        user_id=conversation.user_id,
        title=conversation.title,
        status=conversation.status,
        model_id=conversation.model_id,
        token_count=conversation.token_count,
        message_count=conversation.message_count,
        last_message_at=conversation.last_message_at,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=message_responses,
    )


@router.get("/{conversation_id}/turns")
async def get_conversation_turns(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get agent-LLM interaction trace grouped by turns."""
    conversation = await ConversationService.get_conversation_by_id(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    if conversation.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    session = AgentSession(conversation_id)
    if not session.messages:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No interaction data for this conversation")

    data = session.get_turns()
    turns = data["turns"]
    summary = data["summary"]

    # Add turn_id
    for i, t in enumerate(turns):
        t["turn_id"] = i + 1

    return TraceResponse(
        conversation_id=conversation_id,
        title=conversation.title or "",
        turns=turns,
        summary=summary,
    )


@router.post("/{conversation_id}/generate-title")
async def generate_conversation_title(
    conversation_id: str,
    first_message: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Generate a concise title for the conversation based on the first user message."""
    conversation = await ConversationService.get_conversation_by_id(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    if conversation.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    title = await ConversationService.generate_title(db, conversation_id, first_message)
    return {"title": title}


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Delete conversation."""
    conversation = await ConversationService.get_conversation_by_id(db, conversation_id)
    if not conversation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    if conversation.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    conversation.status = "deleted"
    await db.commit()

    return {"success": True, "message": "Conversation deleted"}
