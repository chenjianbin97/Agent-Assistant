"""
ChatOrchestrator - 对话流程编排器

职责：编排完整对话流程。检索和 ReAct 循环已下沉到 AgentRuntime。
"""
import time
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from schemas.llm import ImageContent
from schemas import (
    QueryRequest, QueryResponse, RetrievalResult, SpanInfoSchema,
    DoneEvent, ErrorEvent,
)
from core.logging import log
from core.tracing import span, get_current_trace
from .conversation_manager import ConversationManager


class ChatOrchestrator:
    """对话流程编排器。"""

    def __init__(self):
        self.manager = ConversationManager()

    # ── Non-streaming (保留，供内部/测试使用) ────────────────────

    async def chat(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
    ) -> QueryResponse:
        """处理单轮对话（非流式）。"""
        start_time = time.time()

        async with span("rag.query", {"question_length": len(request.question), "user_id": user_id}):
            runtime = await self.manager.get_or_create(request.conversation_id)

            if request.conversation_id:
                compressed = await runtime.session.maybe_compress(runtime.llm)
                if compressed:
                    log.info(f"[Orchestrator] Session 已压缩，当前消息数: {runtime.session.message_count}")
                runtime.session.add_user(request.question)

            answer, last_response = await runtime.run()

            model_used = last_response.get("model", runtime.llm.primary_model)
            token_usage = last_response.get("usage", {})
            duration = int((time.time() - start_time) * 1000)

            trace = get_current_trace()
            spans = [SpanInfoSchema(**s.to_dict()) for s in trace.spans] if trace else []
            trace_id_value = trace.trace_id if trace else trace_id

            return self._build_response(
                answer=answer,
                request=request,
                user_id=user_id,
                references=[],
                duration_ms=duration,
                trace_id=trace_id_value,
                spans=spans,
                model_used=model_used,
                token_usage=token_usage,
            )

    # ── Streaming (主入口) ───────────────────────────────────────

    async def chat_stream(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
        images: Optional[List[ImageContent]] = None,
    ):
        """处理单轮对话（流式），yield SSE 事件。"""
        start_time = time.time()

        try:
            runtime = await self.manager.get_or_create(request.conversation_id)

            if request.conversation_id:
                compressed = await runtime.session.maybe_compress(runtime.llm)
                if compressed:
                    log.info(f"[Orchestrator] Session 已压缩，当前消息数: {runtime.session.message_count}")
                runtime.session.add_user(request.question, images=images, image_id=request.image_id)

            async for event in runtime.run_stream():
                yield event

            duration = int((time.time() - start_time) * 1000)
            last_msg = runtime.session.last_assistant_message
            yield DoneEvent(
                model_used=last_msg.model or runtime.llm.primary_model if last_msg else runtime.llm.primary_model,
                token_usage=last_msg.usage or {} if last_msg else {},
                duration_ms=duration,
                trace_id=trace_id,
            )

        except Exception as e:
            log.exception("[Orchestrator] chat_stream 出错")
            yield ErrorEvent(message=str(e))
            raise

    # ── Helpers ──────────────────────────────────────────────────

    def _build_response(
        self,
        answer: str,
        request: QueryRequest,
        user_id: str,
        references: List[RetrievalResult],
        duration_ms: int,
        trace_id: str,
        spans: List[SpanInfoSchema],
        model_used: str,
        token_usage: dict,
    ) -> QueryResponse:
        return QueryResponse(
            answer=answer,
            question=request.question,
            rewritten_question=None,
            rewrite_type=None,
            references=references,
            model_used=model_used,
            token_usage=token_usage,
            duration_ms=duration_ms,
            trace_id=trace_id,
            spans=spans,
            intent=None,
            intent_confidence=None,
            candidate_tools=None,
        )
