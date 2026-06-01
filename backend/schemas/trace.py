"""
Trace schemas for RAG and agent-LLM interaction tracing.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from .rag import SpanInfoSchema  # reuse from rag.py


# ===== RAG Trace Schemas =====

class RagTraceResponse(BaseModel):
    """RAG trace response schema."""
    trace_id: str
    user_id: str
    question: str
    kb_ids: Optional[List[str]] = None
    top_k: int = 5
    score_threshold: int = 70
    answer: Optional[str] = None
    model_used: Optional[str] = None
    references_count: int = 0
    token_usage: Optional[Dict[str, int]] = None
    spans: List[SpanInfoSchema] = []
    total_duration_ms: int
    success: bool = True
    error_message: Optional[str] = None
    created_at: datetime


class RagTraceListResponse(BaseModel):
    """Paginated RAG trace list response."""
    total: int
    traces: List[RagTraceResponse]


class TraceQueryParams(BaseModel):
    """Query params for tracing."""
    trace_id: Optional[str] = None
    user_id: Optional[str] = None
    success: Optional[bool] = None
    min_duration_ms: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    limit: int = Field(default=20, le=100)
    offset: int = Field(default=0, ge=0)


# ===== Agent-LLM Interaction Trace Schemas =====

class ToolCallSchema(BaseModel):
    id: str
    name: str
    arguments: Dict[str, Any]


class AssistantInteraction(BaseModel):
    type: str = "assistant"
    round: int
    model: str
    content: str
    reasoning: Optional[str] = None
    tool_calls: List[ToolCallSchema] = []
    usage: Dict[str, int] = {}
    duration_ms: int = 0


class ToolResultInteraction(BaseModel):
    type: str = "tool_result"
    tool_name: str
    tool_call_id: str
    content: str
    content_truncated: bool = False
    is_error: bool = False
    summary: str


class TurnStats(BaseModel):
    llm_calls: int
    tool_calls: int
    tokens: int
    duration_ms: int


class TurnSchema(BaseModel):
    turn_id: int
    user_message: str
    interactions: List[Dict[str, Any]]
    stats: TurnStats


class TraceSummary(BaseModel):
    total_turns: int
    total_llm_calls: int
    total_tool_calls: int
    total_tokens: int
    total_duration_ms: int
    models_used: List[str]


class TraceResponse(BaseModel):
    conversation_id: str
    title: str
    turns: List[TurnSchema]
    summary: TraceSummary
