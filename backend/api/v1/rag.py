"""
RAG API routes.
"""
from typing import Optional, List
from uuid import uuid4
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.logging import log
from core.tracing import new_trace, trace_ctx
from schemas import QueryRequest
from schemas.user import UserResponse
from services.agent import ChatOrchestrator
from .auth import get_current_user

router = APIRouter()
orchestrator = ChatOrchestrator()

import os
import base64
from schemas.llm import ImageContent
from core.config import get_settings

ALLOWED_MIME_EXT = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp"}

def _load_images(image_id: str) -> Optional[List[ImageContent]]:
    """根据 image_id 从磁盘加载图片为 ImageContent 列表。

    目前每次只加载单张。返回 None 表示图片未找到。
    """
    settings = get_settings()
    upload_dir = os.path.join(settings.upload_dir, "images")

    # 遍历可能的扩展名查找文件
    for ext, media_type in ALLOWED_MIME_EXT.items():
        filepath = os.path.join(upload_dir, f"{image_id}.{ext}")
        if os.path.isfile(filepath):
            with open(filepath, "rb") as f:
                data = base64.b64encode(f.read()).decode("utf-8")
            return [ImageContent(base64=data, media_type=media_type)]

    return None


@router.post("/query/stream-events")
async def stream_events(
    request: QueryRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Stream agent process events (plan, tool_call, tool_result, content, done, error)."""
    import json

    trace_id = str(uuid4())

    # 加载图片（如有）
    images = None
    if request.image_id:
        images = _load_images(request.image_id)
        if images:
            log.info(f"Stream-events: trace_id={trace_id} image_count={len(images)}")
        else:
            log.warning(f"Stream-events: image_id={request.image_id} not found, continuing as text-only")

    log.info(f"Stream-events API: trace_id={trace_id} question={request.question[:50]}...")

    async def generate():
        ctx = new_trace(trace_id=trace_id, user_id=current_user.id)
        token = trace_ctx.set(ctx)
        try:
            async for event in orchestrator.chat_stream(db, request, current_user.id, trace_id=trace_id, images=images):
                yield f"data: {event.model_dump_json()}\n\n"
        except Exception as e:
            log.error(f"Stream-events error: {trace_id} {e}")
            import traceback
            log.error(traceback.format_exc())
            from schemas.rag import ErrorEvent
            err = ErrorEvent(message=str(e))
            yield f"data: {err.model_dump_json()}\n\n"
        finally:
            trace_ctx.reset(token)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
    )
