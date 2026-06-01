"""API v1 routes."""
from fastapi import APIRouter
from .auth import router as auth_router
from .knowledge_base import router as kb_router
from .document import router as doc_router
from .conversation import router as conv_router
from .chat import router as chat_router

from .admin import router as admin_router
from .web_page import router as web_page_router
from .images import router as images_router

router = APIRouter(prefix="/api/v1")

router.include_router(auth_router, prefix="/auth", tags=["Authentication"])
router.include_router(kb_router, prefix="/knowledge-bases", tags=["Knowledge Base"])
router.include_router(doc_router, prefix="/documents", tags=["Document"])
router.include_router(conv_router, prefix="/conversations", tags=["Conversation"])
router.include_router(chat_router, prefix="/rag", tags=["RAG"])

router.include_router(admin_router, prefix="/admin", tags=["Admin"])
router.include_router(web_page_router, prefix="/web_pages", tags=["Web Page"])
router.include_router(images_router, prefix="/images", tags=["Images"])
