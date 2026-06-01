"""
Admin API routes for backend management.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update
from typing import List, Optional
from core.database import get_db
from core.logging import log
from schemas.user import UserResponse
from models import User, KnowledgeBase, Document, DocumentChunk, Conversation, Message
from services.llm import EmbeddingService

from .auth import get_current_user

router = APIRouter()


def require_admin(current_user: UserResponse = Depends(get_current_user)) -> UserResponse:
    """Require admin role."""
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


@router.get("/stats")
async def get_admin_stats(
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(require_admin),
):
    """Get comprehensive admin statistics."""
    # User stats
    total_users = await db.execute(select(func.count(User.id)))
    total_users = total_users.scalar() or 0

    active_users = await db.execute(select(func.count(User.id)).where(User.is_active == True))
    active_users = active_users.scalar() or 0

    # KB stats
    total_kbs = await db.execute(select(func.count(KnowledgeBase.id)).where(KnowledgeBase.status == "active"))
    total_kbs = total_kbs.scalar() or 0

    # Document stats
    total_docs = await db.execute(select(func.count(Document.id)))
    total_docs = total_docs.scalar() or 0

    completed_docs = await db.execute(select(func.count(Document.id)).where(Document.status == "completed"))
    completed_docs = completed_docs.scalar() or 0

    pending_docs = await db.execute(select(func.count(Document.id)).where(Document.status.in_(["pending", "error"])))
    pending_docs = pending_docs.scalar() or 0

    processing_docs = await db.execute(select(func.count(Document.id)).where(Document.status == "processing"))
    processing_docs = processing_docs.scalar() or 0

    # Chunk stats
    total_chunks = await db.execute(select(func.sum(Document.chunk_count)).where(Document.status == "completed"))
    total_chunks = total_chunks.scalar() or 0

    # Conversation stats
    total_conversations = await db.execute(select(func.count(Conversation.id)))
    total_conversations = total_conversations.scalar() or 0

    total_messages = await db.execute(select(func.count(Message.id)))
    total_messages = total_messages.scalar() or 0

    return {
        "users": {
            "total": total_users,
            "active": active_users,
        },
        "knowledge_bases": {
            "total": total_kbs,
        },
        "documents": {
            "total": total_docs,
            "completed": completed_docs,
            "pending": pending_docs,
            "processing": processing_docs,
        },
        "chunks": {
            "total": total_chunks,
        },
        "conversations": {
            "total": total_conversations,
            "total_messages": total_messages,
        },
    }


@router.get("/worker/stats")
async def get_worker_stats(
    current_user: UserResponse = Depends(require_admin),
):
    """Get arq worker statistics."""
    from core.job_queue import get_arq_pool
    try:
        pool = await get_arq_pool()
        # arq 没有内置 inspect API，返回基础连接状态
        return {
            "status": "healthy",
            "queue": "default",
            "message": "arq worker status can be checked via worker logs",
        }
    except Exception as e:
        log.error(f"arq stats error: {e}")
        return {
            "status": "error",
            "error": str(e),
        }


@router.get("/documents")
async def list_all_documents(
    skip: int = 0,
    limit: int = 100,
    status: str = None,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(require_admin),
):
    """List all documents with optional status filter."""
    query = select(Document).order_by(Document.created_at.desc())

    if status:
        query = query.where(Document.status == status)

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    documents = result.scalars().all()

    return [
        {
            "id": doc.id,
            "kb_id": doc.kb_id,
            "original_filename": doc.original_filename,
            "file_type": doc.file_type,
            "file_size": doc.file_size,
            "status": doc.status,
            "chunk_count": doc.chunk_count,
            "error_message": doc.error_message,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "processed_at": doc.processed_at.isoformat() if doc.processed_at else None,
        }
        for doc in documents
    ]


@router.post("/documents/{doc_id}/reprocess")
async def reprocess_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(require_admin),
):
    """Reprocess a document (delete chunks/vectors and re-process)."""
    # CAS: atomically set status to 'processing' only if it's not already 'processing'
    result = await db.execute(
        update(Document)
        .where(Document.id == doc_id, Document.status != "processing")
        .values(status="processing")
    )

    if result.rowcount == 0:
        doc_result = await db.execute(select(Document).where(Document.id == doc_id))
        doc = doc_result.scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        raise HTTPException(status_code=400, detail="Document is already being processed")

    # Get document to know kb_id (before we delete it)
    doc_result = await db.execute(select(Document).where(Document.id == doc_id))
    doc = doc_result.scalar_one_or_none()
    kb_id = doc.kb_id if doc else None

    # Get all chunks for this document
    chunks_result = await db.execute(select(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    chunks = chunks_result.scalars().all()
    chunk_count = len(chunks)

    # Delete existing chunks from database
    for chunk in chunks:
        await db.delete(chunk)
    log.info(f"Deleted {len(chunks)} chunks from database for document {doc_id}")

    # Update KB total_chunks
    if kb_id:
        kb_result = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
        kb = kb_result.scalar_one_or_none()
        if kb:
            kb.total_chunks = max(0, kb.total_chunks - chunk_count)

    # Reset document fields (status is already 'processing' from CAS above)
    if doc:
        doc.chunk_count = 0
        doc.processed_at = None
        doc.error_message = None

    await db.commit()

    # Trigger processing task
    from core.job_queue import get_arq_pool
    pool = await get_arq_pool()
    await pool.enqueue_job('process_document_task', doc_id)

    return {"message": "Document reprocessing started", "doc_id": doc_id}


@router.get("/knowledge-bases")
async def list_all_knowledge_bases(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(require_admin),
):
    """List all knowledge bases."""
    query = select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(query)
    kbs = result.scalars().all()

    return [
        {
            "id": kb.id,
            "name": kb.name,
            "description": kb.description,
            "owner_id": kb.owner_id,
            "is_public": kb.is_public,
            "document_count": kb.document_count,
            "total_chunks": kb.total_chunks,
            "status": kb.status,
            "created_at": kb.created_at.isoformat() if kb.created_at else None,
        }
        for kb in kbs
    ]


@router.get("/messages")
async def list_messages(
    conversation_id: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(require_admin),
):
    """List messages, optionally filtered by conversation_id."""
    query = select(Message).order_by(Message.created_at.desc())

    if conversation_id:
        query = query.where(Message.conversation_id == conversation_id)

    query = query.offset(skip).limit(limit)
    result = await db.execute(query)
    messages = result.scalars().all()

    return [
        {
            "id": msg.id,
            "conversation_id": msg.conversation_id,
            "role": msg.role,
            "content": msg.content[:500] + "..." if len(msg.content) > 500 else msg.content,
            "references": msg.references,
            "message_metadata": msg.message_metadata,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }
        for msg in messages
    ]
