"""
Tracing infrastructure for request lifecycle management.
Provides span-based instrumentation with context propagation.
"""
from contextvars import ContextVar
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List, Any, AsyncGenerator
from uuid import uuid4
from loguru import logger

trace_ctx: ContextVar[Optional["TraceContext"]] = ContextVar("trace_ctx", default=None)


@dataclass
class SpanInfo:
    """Immutable span record for reporting."""
    name: str
    duration_ms: int
    success: bool
    error: Optional[str] = None
    attrs: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "duration_ms": self.duration_ms,
            "success": self.success,
            "error": self.error,
            "attrs": self.attrs,
        }


@dataclass
class TraceContext:
    """Per-request trace context stored in contextvars."""
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    start_time: datetime
    end_time: Optional[datetime] = None
    user_id: Optional[str] = None
    request_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)
    _spans: List[SpanInfo] = field(default_factory=list)

    def add_span(self, span: SpanInfo):
        self._spans.append(span)

    @property
    def spans(self) -> List[SpanInfo]:
        return list(self._spans)

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id,
            "user_id": self.user_id,
            "request_id": self.request_id,
            "metadata": self.metadata,
            "spans": [s.to_dict() for s in self._spans],
        }


def get_current_trace() -> Optional[TraceContext]:
    """Get current trace context."""
    return trace_ctx.get()


def new_trace(trace_id: Optional[str] = None, user_id: Optional[str] = None) -> TraceContext:
    """Create a new root trace context."""
    return TraceContext(
        trace_id=trace_id or uuid4().hex,
        span_id=uuid4().hex[:8],
        parent_span_id=None,
        start_time=datetime.now(),
        user_id=user_id,
    )


@asynccontextmanager
async def span(name: str, attrs: dict = None) -> AsyncGenerator[TraceContext, None]:
    """
    Async context manager for creating a span within a trace.

    Usage:
        async with span("embed_question", {"question_length": 10}):
            vector = await embed(question)
    """
    from datetime import timedelta
    parent = trace_ctx.get()

    span_id = uuid4().hex[:8]
    ctx = TraceContext(
        trace_id=parent.trace_id if parent else uuid4().hex,
        span_id=span_id,
        parent_span_id=parent.span_id if parent else None,
        start_time=datetime.now(),
        user_id=parent.user_id if parent else None,
    )

    token = trace_ctx.set(ctx)

    # Update global logger extra so all log statements in this span have trace context
    prev_trace_id = getattr(logger, "extra", {}).get("trace_id", "-")
    prev_span_id = getattr(logger, "extra", {}).get("span_id", "-")
    if hasattr(logger, "extra"):
        logger.extra["trace_id"] = ctx.trace_id
        logger.extra["span_id"] = span_id

    logger.info(f"[{name}] start", extra={"trace_id": ctx.trace_id, "span_id": span_id})

    span_success = True
    span_error = None
    try:
        yield ctx
    except Exception as e:
        span_success = False
        span_error = str(e)
        error_str = str(e)
        # 使用 %s 格式化避免 loguru 对 { } 二次解析
        logger.error("[%s] error: %s", name, error_str, extra={"trace_id": ctx.trace_id, "span_id": span_id})
        raise
    finally:
        duration_ms = int((datetime.now() - ctx.start_time).total_seconds() * 1000)
        logger.info(f"[{name}] end", extra={"trace_id": ctx.trace_id, "span_id": span_id})

        span_info = SpanInfo(
            name=name,
            duration_ms=duration_ms,
            success=span_success,
            error=span_error,
            attrs=attrs or {},
        )
        ctx.add_span(span_info)

        # If this is the root span, record end time
        if parent is None:
            ctx.end_time = datetime.now()

        # Restore previous trace context in logger extra
        if hasattr(logger, "extra"):
            logger.extra["trace_id"] = prev_trace_id
            logger.extra["span_id"] = prev_span_id

        trace_ctx.reset(token)
