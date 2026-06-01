"""
Knowledge base schemas.
"""
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class KnowledgeBaseStatus(str, Enum):
    """Knowledge base status."""
    ACTIVE = "active"
    PROCESSING = "processing"
    ERROR = "error"


class KnowledgeBaseCreate(BaseModel):
    """Knowledge base creation schema."""
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    is_public: bool = False
    embedding_model: str = "text-embedding-3-small"
    chunk_size: int = Field(default=512, ge=100, le=2000)
    chunk_overlap: int = Field(default=50, ge=0, le=500)


class KnowledgeBaseUpdate(BaseModel):
    """Knowledge base update schema."""
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    is_public: Optional[bool] = None


class KnowledgeBaseResponse(BaseModel):
    """Knowledge base response schema."""
    id: str
    name: str
    description: Optional[str]
    owner_id: str
    is_public: bool
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    status: str
    document_count: int
    total_chunks: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentStatus(str, Enum):
    """Document status."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


class DocumentCreate(BaseModel):
    """Document creation schema."""
    kb_id: str
    filename: str
    original_filename: str
    file_path: str
    file_size: int
    file_type: str
    mime_type: Optional[str] = None


class DocumentResponse(BaseModel):
    """Document response schema."""
    id: str
    kb_id: str
    filename: str
    original_filename: str
    file_size: int
    file_type: str
    mime_type: Optional[str]
    status: str
    error_message: Optional[str]
    chunk_count: int
    processed_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class DocumentChunkResponse(BaseModel):
    """Document chunk response schema."""
    id: str
    document_id: str
    content: str
    chunk_index: int
    start_pos: Optional[int]
    end_pos: Optional[int]
    token_count: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True
