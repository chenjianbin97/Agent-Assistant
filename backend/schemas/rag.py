"""
RAG schemas.
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum


class RewriteType(str, Enum):
    """Rewrite type."""
    CLARIFICATION = "clarification"
    EXPANSION = "expansion"
    CORRECTION = "correction"
    NONE = "none"


class IntentType(str, Enum):
    """Intent type."""
    FACT_QUERY = "fact_query"
    TASK_EXECUTION = "task_execution"
    CHITCHAT = "chitchat"
    COMPARISON = "comparison"


class QueryRequest(BaseModel):
    """Query request schema."""
    question: str = Field(..., min_length=1, max_length=2000)
    kb_ids: Optional[List[str]] = None
    doc_ids: Optional[List[str]] = None
    conversation_id: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    # RRF scores are rank-based (typically 0.01-0.03), not cosine similarity (0.7+)
    # Using 0.0 to skip threshold filtering; results already limited by top_k
    score_threshold: float = Field(default=0.0, ge=0.0, le=1.0)
    stream: bool = False
    model_id: Optional[str] = None
    image_id: Optional[str] = None  # 新增


class RetrievalResult(BaseModel):
    """Retrieval result schema."""
    chunk_id: str
    content: str
    document_id: str
    document_name: str
    score: float
    metadata: Optional[Dict[str, Any]] = None


class SpanInfoSchema(BaseModel):
    """Span info for tracing."""
    name: str
    duration_ms: int
    success: bool
    error: Optional[str] = None
    attrs: Dict[str, Any] = {}


class QueryResponse(BaseModel):
    """Query response schema."""
    answer: str
    question: str
    rewritten_question: Optional[str]
    rewrite_type: Optional[RewriteType]
    references: List[RetrievalResult]
    model_used: str
    token_usage: Dict[str, int]
    duration_ms: int
    trace_id: Optional[str] = None
    spans: List[SpanInfoSchema] = []
    # 意图识别结果
    intent: Optional[str] = None
    intent_confidence: Optional[float] = None
    candidate_tools: Optional[List[str]] = None


class StreamResponse(BaseModel):
    """Stream response schema."""
    type: str  # token, reference, done, error
    content: Optional[str] = None
    reference: Optional[RetrievalResult] = None
    token_usage: Optional[Dict[str, int]] = None
    duration_ms: Optional[int] = None


class RewriteRequest(BaseModel):
    """Rewrite request schema."""
    question: str = Field(..., min_length=1, max_length=2000)
    context: Optional[str] = None


class RewriteResponse(BaseModel):
    """Rewrite response schema."""
    original_question: str
    rewritten_question: str
    rewrite_type: RewriteType
    model_used: str


class IntentRequest(BaseModel):
    """Intent request schema."""
    question: str = Field(..., min_length=1, max_length=500)


class IntentResponse(BaseModel):
    """Intent response schema."""
    question: str
    intent: IntentType
    confidence: float
    entities: List[str]
    model_used: str


# ========== Agent Stream Event Schemas ==========

class PlanStep(BaseModel):
    """计划中的单个步骤"""
    id: str
    purpose: str
    content: str
    condition: Optional[str] = None


class AgentEvent(BaseModel):
    """Agent 流式事件基类"""
    type: str
    timestamp: Optional[int] = None


class PlanEvent(AgentEvent):
    """生成执行计划事件"""
    type: str = "plan"
    steps: List[PlanStep]


class ToolCallEvent(AgentEvent):
    """开始调用工具事件"""
    type: str = "tool_call"
    step_id: Optional[str] = None
    tool_name: str
    arguments: Optional[Dict[str, Any]] = None


class ToolResultEvent(AgentEvent):
    """工具执行完成事件"""
    type: str = "tool_result"
    step_id: Optional[str] = None
    tool_name: str
    success: bool
    summary: str
    result: Optional[Any] = None
    is_error: bool = False


class ThinkingEvent(AgentEvent):
    """LLM 思考内容事件"""
    type: str = "thinking"
    content: str
    category: Optional[str] = None  # "plan" | "step"


class StepDoneEvent(AgentEvent):
    """单个 step 执行完成事件"""
    type: str = "step_done"
    step_id: str


class ContentEvent(AgentEvent):
    """最终答案 token 事件"""
    type: str = "content"
    chunk: str


class DoneEvent(AgentEvent):
    """全部完成事件"""
    type: str = "done"
    model_used: str
    token_usage: Dict[str, int]
    duration_ms: int
    trace_id: Optional[str] = None


class ErrorEvent(AgentEvent):
    """执行出错事件"""
    type: str = "error"
    message: str
    step_id: Optional[str] = None


# SSE 流中的事件 union 类型（用于类型标注）
AgentStreamEvent = PlanEvent | ToolCallEvent | ToolResultEvent | ThinkingEvent | StepDoneEvent | ContentEvent | DoneEvent | ErrorEvent
