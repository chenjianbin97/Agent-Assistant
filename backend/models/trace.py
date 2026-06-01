"""
Trace models for persistent tracing storage.
"""
from sqlalchemy import Column, String, Text, Integer, DateTime, JSON, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from core.database import Base


class Trace(Base):
    """Persistent trace record for RAG queries."""

    __tablename__ = "traces"

    id = Column(String(36), primary_key=True)
    trace_id = Column(String(36), unique=True, nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # Request info
    question = Column(Text, nullable=False)
    kb_ids = Column(JSON, nullable=True)  # List[str]
    top_k = Column(Integer, default=5)
    score_threshold = Column(Integer, default=70)  # stored as int (0-100)

    # Response info
    answer = Column(Text, nullable=True)
    model_used = Column(String(100), nullable=True)
    references_count = Column(Integer, default=0)
    token_usage = Column(JSON, nullable=True)  # {"prompt": n, "completion": n, "total": n}

    # Tracing info
    spans = Column(JSON, nullable=False)  # List[SpanInfo]
    total_duration_ms = Column(Integer, nullable=False)

    # Status
    success = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
