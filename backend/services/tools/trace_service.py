"""
Trace service for persisting RAG call traces.
"""
import uuid
from typing import Optional, List
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, desc, func
from core.logging import log
from models import Trace
from schemas.trace import TraceQueryParams, RagTraceResponse, RagTraceListResponse, SpanInfoSchema


class TraceService:
    """Trace service for storing and querying RAG traces."""

    @staticmethod
    async def save_trace(
        db: AsyncSession,
        trace_id: str,
        user_id: str,
        question: str,
        kb_ids: Optional[List[str]],
        top_k: int,
        score_threshold: float,
        answer: Optional[str],
        model_used: Optional[str],
        references_count: int,
        token_usage: Optional[dict],
        spans: List[SpanInfoSchema],
        total_duration_ms: int,
        success: bool = True,
        error_message: Optional[str] = None,
    ) -> Trace:
        """Save a trace record."""
        try:
            trace = Trace(
                id=str(uuid.uuid4()),
                trace_id=trace_id,
                user_id=user_id,
                question=question,
                kb_ids=kb_ids,
                top_k=top_k,
                score_threshold=int(score_threshold * 100),  # store as 0-100 int
                answer=answer,
                model_used=model_used,
                references_count=references_count,
                token_usage=token_usage,
                spans=[s.model_dump() for s in spans],
                total_duration_ms=total_duration_ms,
                success=success,
                error_message=error_message,
            )
            db.add(trace)
            await db.commit()
            log.info(f"Saved trace: trace_id={trace_id}, duration={total_duration_ms}ms, success={success}")
            return trace
        except Exception as e:
            log.error(f"Failed to save trace: {e}")
            await db.rollback()
            raise

    @staticmethod
    async def get_trace_by_trace_id(db: AsyncSession, trace_id: str) -> Optional[Trace]:
        """Get a trace by its trace_id."""
        result = await db.execute(
            select(Trace).where(Trace.trace_id == trace_id)
        )
        return result.scalar_one_or_none()

    @classmethod
    async def query_traces(
        cls, db: AsyncSession, params: TraceQueryParams
    ) -> RagTraceListResponse:
        """Query traces with filters and pagination."""
        conditions = []

        if params.trace_id:
            conditions.append(Trace.trace_id == params.trace_id)
        if params.user_id:
            conditions.append(Trace.user_id == params.user_id)
        if params.success is not None:
            conditions.append(Trace.success == params.success)
        if params.min_duration_ms is not None:
            conditions.append(Trace.total_duration_ms >= params.min_duration_ms)
        if params.start_date:
            conditions.append(Trace.created_at >= params.start_date)
        if params.end_date:
            conditions.append(Trace.created_at <= params.end_date)

        # Count total
        count_query = select(func.count(Trace.id))
        if conditions:
            count_query = count_query.where(and_(*conditions))
        count_result = await db.execute(count_query)
        total = count_result.scalar() or 0

        # Query traces with pagination
        query = select(Trace)
        if conditions:
            query = query.where(and_(*conditions))
        query = query.order_by(desc(Trace.created_at))
        query = query.offset(params.offset).limit(params.limit)

        result = await db.execute(query)
        traces = result.scalars().all()

        return RagTraceListResponse(
            total=total,
            traces=[
                RagTraceResponse(
                    trace_id=t.trace_id,
                    user_id=t.user_id,
                    question=t.question,
                    kb_ids=t.kb_ids,
                    top_k=t.top_k,
                    score_threshold=t.score_threshold,
                    answer=t.answer,
                    model_used=t.model_used,
                    references_count=t.references_count,
                    token_usage=t.token_usage,
                    spans=[SpanInfoSchema(**s) for s in (t.spans or [])],
                    total_duration_ms=t.total_duration_ms,
                    success=t.success,
                    error_message=t.error_message,
                    created_at=t.created_at,
                )
                for t in traces
            ],
        )
