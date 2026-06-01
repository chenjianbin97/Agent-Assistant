"""
Document API routes.
"""
from typing import List
import uuid
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from core.database import get_db
from core.exceptions import NotFoundError, ValidationError
from schemas import DocumentResponse, DocumentChunkResponse
from schemas.user import UserResponse
from knowledge import DocumentService
from models import Document, KnowledgeBase
from .auth import get_current_user

router = APIRouter()


@router.get("", response_model=List[DocumentResponse])
async def list_documents(
    kb_id: str,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """List documents in knowledge base."""
    docs = await DocumentService.get_documents(db, kb_id, skip=skip, limit=limit)
    return [DocumentResponse.model_validate(doc) for doc in docs]


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    kb_id: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Upload document without processing."""
    try:
        content = await file.read()
        doc = await DocumentService.create_document(db, kb_id, file.filename, content)
        return DocumentResponse.model_validate(doc)
    except ValidationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# ========== Conversation Attachment APIs (must be before /{doc_id} routes) ==========

@router.post("/conversations/{conversation_id}/attachments")
async def upload_conversation_attachment(
    conversation_id: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Upload file and attach to conversation.

    1. Get or create a dedicated knowledge base for this conversation
    2. Upload document
    3. Trigger background processing
    4. Return doc_id for frontend polling
    """
    # 1. Get or create session-specific knowledge base
    kb_result = await db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.name == f"session-{conversation_id}",
            KnowledgeBase.status == "active"
        )
    )
    kb = kb_result.scalar_one_or_none()

    if not kb:
        kb = KnowledgeBase(
            id=str(uuid.uuid4()),
            name=f"session-{conversation_id}",
            description=f"Conversation {conversation_id} attachments",
            owner_id=current_user.id,
            status="active",
            is_public=False,
        )
        db.add(kb)
        await db.commit()
        await db.refresh(kb)

    # 2. Create document record
    content = await file.read()
    doc = await DocumentService.create_document(db, kb.id, file.filename, content)

    # 3. Trigger background processing
    from core.job_queue import get_arq_pool
    pool = await get_arq_pool()
    await pool.enqueue_job('process_document_task', doc.id)

    return {
        "doc_id": doc.id,
        "kb_id": kb.id,
        "filename": doc.original_filename,
        "status": doc.status,
    }


@router.post("/{doc_id}/process")
async def process_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Process document: extract text, chunk, embed and store in pgvector."""
    # CAS: atomically set status to 'processing' only if it's not already 'processing'
    result = await db.execute(
        update(Document)
        .where(Document.id == doc_id, Document.status != "processing")
        .values(status="processing")
    )

    # rowcount == 0 means the document is either not found or already in 'processing' state
    if result.rowcount == 0:
        # Check if document exists
        doc = await DocumentService.get_document_by_id(db, doc_id)
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Document is already being processed")

    # Trigger background processing task
    from core.job_queue import get_arq_pool
    pool = await get_arq_pool()
    await pool.enqueue_job('process_document_task', doc_id)

    return {"message": "Document processing started", "doc_id": doc_id}


@router.get("/{doc_id}/status")
async def get_document_status(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get document processing status."""
    doc = await DocumentService.get_document_by_id(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return {
        "doc_id": doc.id,
        "status": doc.status,
        "filename": doc.original_filename,
        "error_message": doc.error_message,
    }


@router.get("/{doc_id}/chunks", response_model=List[DocumentChunkResponse])
async def get_document_chunks(
    doc_id: str,
    skip: int = 0,
    limit: int = 500,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get all chunks for a document."""
    doc = await DocumentService.get_document_by_id(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    chunks = await DocumentService.get_chunks(db, doc_id, skip=skip, limit=limit)
    return [DocumentChunkResponse.model_validate(chunk) for chunk in chunks]


@router.get("/{doc_id}/content")
async def get_document_content(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Get document file content."""
    doc = await DocumentService.get_document_by_id(db, doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    # Only support text-based file types for preview
    text_types = ["txt", "md", "markdown", "json"]
    if doc.file_type not in text_types:
        return {
            "content": f"[此文件类型 ({doc.file_type}) 不支持在线预览，请下载后查看]",
            "filename": doc.original_filename,
            "file_type": doc.file_type,
            "is_previewable": False,
        }

    try:
        with open(doc.file_path, "r", encoding="utf-8") as f:
            content = f.read()
        return {"content": content, "filename": doc.original_filename, "file_type": doc.file_type, "is_previewable": True}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Failed to read file: {str(e)}")


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Delete document."""
    try:
        await DocumentService.delete_document(db, doc_id)

        return {"success": True, "message": "Document deleted"}
    except NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
