"""
Conversation schemas.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class ConversationStatus(str, Enum):
    """Conversation status."""
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


class ConversationCreate(BaseModel):
    """Conversation creation schema."""
    title: Optional[str] = Field(None, max_length=200)
    model_id: Optional[str] = None


class ConversationResponse(BaseModel):
    """Conversation response schema."""
    id: str
    user_id: str
    title: Optional[str]
    status: str
    model_id: Optional[str]
    token_count: int
    message_count: int
    last_message_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MessageRole(str, Enum):
    """Message role."""
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class MessageCreate(BaseModel):
    """Message creation schema."""
    role: MessageRole
    content: str
    metadata: Optional[Dict[str, Any]] = None
    references: Optional[List[Dict[str, Any]]] = None  # 独立保存召回引用


class Reference(BaseModel):
    """Document reference."""
    document_id: str
    document_name: str
    chunk_index: int
    content: str
    score: float


class MessageResponse(BaseModel):
    """Message response schema."""
    id: str
    conversation_id: str
    role: str
    content: str
    metadata: Optional[Dict[str, Any]]
    references: Optional[List[Dict[str, Any]]]  # Changed to Dict to accept raw JSON
    created_at: datetime

    class Config:
        from_attributes = True


class ConversationDetailResponse(ConversationResponse):
    """Conversation detail with messages."""
    messages: List[MessageResponse] = []
