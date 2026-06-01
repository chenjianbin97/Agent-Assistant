"""
ChatOrchestrator - 对话流程编排器

职责：纯转发层，所有逻辑由 AgentRuntime 接管。
"""
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession

from schemas.llm import ImageContent
from schemas import QueryRequest, QueryResponse
from core.logging import log
from .conversation_manager import ConversationManager


class ChatOrchestrator:
    """对话流程编排器。"""

    def __init__(self):
        self.manager = ConversationManager()

    async def chat(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
    ) -> QueryResponse:
        """处理单轮对话（非流式）。"""
        runtime = await self.manager.get_or_create(request.conversation_id)
        answer, meta = await runtime.run(
            request.question,
            image_id=request.image_id,
        )
        return QueryResponse(
            answer=answer,
            question=request.question,
            model_used=meta.get("model", ""),
            token_usage=meta.get("usage", {}),
            duration_ms=0,
            trace_id=trace_id,
        )

    async def chat_stream(
        self,
        db: AsyncSession,
        request: QueryRequest,
        user_id: str,
        trace_id: str = None,
        images: Optional[List[ImageContent]] = None,
    ):
        """处理单轮对话（流式），纯转发 SSE 事件。"""
        try:
            runtime = await self.manager.get_or_create(request.conversation_id)

            async for event in runtime.run_stream(
                request.question,
                images=images,
                image_id=request.image_id,
            ):
                yield event

        except Exception as e:
            log.exception("[Orchestrator] chat_stream 出错")
            from schemas.rag import ErrorEvent
            yield ErrorEvent(message=str(e))
            raise
