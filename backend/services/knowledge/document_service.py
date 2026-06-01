"""
Document service.
"""
import uuid
import os
import aiofiles
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from core.config import get_settings
from core.exceptions import NotFoundError, ValidationError
from core.logging import log
from models import Document, DocumentChunk, KnowledgeBase
from schemas import DocumentCreate, DocumentResponse

settings = get_settings()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc", ".md", ".txt", ".json"}


class DocumentService:
    """Document service."""

    @staticmethod
    def validate_file_extension(filename: str) -> bool:
        """Validate file extension."""
        ext = os.path.splitext(filename)[1].lower()
        return ext in ALLOWED_EXTENSIONS

    @staticmethod
    def get_file_type(filename: str) -> str:
        """Get file type from filename."""
        ext = os.path.splitext(filename)[1].lower()
        type_map = {
            ".pdf": "pdf",
            ".docx": "docx",
            ".doc": "docx",
            ".md": "markdown",
            ".txt": "txt",
            ".json": "json",
        }
        return type_map.get(ext, "unknown")

    @staticmethod
    async def save_upload_file(file_content: bytes, filename: str) -> tuple:
        """Save uploaded file. Returns (file_path, stored_filename)."""
        upload_dir = settings.upload_dir
        os.makedirs(upload_dir, exist_ok=True)

        file_id = str(uuid.uuid4())
        ext = os.path.splitext(filename)[1].lower()
        stored_filename = f"{file_id}{ext}"
        file_path = os.path.join(upload_dir, stored_filename)

        async with aiofiles.open(file_path, "wb") as f:
            await f.write(file_content)

        return file_path, stored_filename

    @staticmethod
    async def get_document_by_id(db: AsyncSession, doc_id: str) -> Optional[Document]:
        """Get document by ID."""
        result = await db.execute(select(Document).where(Document.id == doc_id))
        return result.scalar_one_or_none()

    @classmethod
    async def create_document(
        cls, db: AsyncSession, kb_id: str, filename: str, file_content: bytes
    ) -> Document:
        """Create document record."""
        # Validate file
        if not cls.validate_file_extension(filename):
            raise ValidationError(f"Unsupported file type: {filename}")

        if len(file_content) > settings.max_upload_size:
            raise ValidationError(f"File too large (max {settings.max_upload_size} bytes)")

        # Save file
        file_path, stored_filename = await cls.save_upload_file(file_content, filename)

        # Create document record
        doc = Document(
            id=str(uuid.uuid4()),
            kb_id=kb_id,
            filename=stored_filename,
            original_filename=filename,
            file_path=file_path,
            file_size=len(file_content),
            file_type=cls.get_file_type(filename),
            status="pending",
        )

        db.add(doc)

        # Update knowledge base document count
        from .knowledge_base_service import KnowledgeBaseService
        await KnowledgeBaseService.update_document_count(db, kb_id, 1)

        await db.commit()
        await db.refresh(doc)

        log.info(f"Created document: {filename} (ID: {doc.id})")
        return doc

    @classmethod
    async def get_documents(
        cls,
        db: AsyncSession,
        kb_id: str,
        skip: int = 0,
        limit: int = 100,
        status: Optional[str] = None,
    ) -> List[Document]:
        """Get documents by knowledge base."""
        query = select(Document).where(Document.kb_id == kb_id)

        if status:
            query = query.where(Document.status == status)

        query = query.order_by(Document.created_at.desc()).offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    @classmethod
    async def delete_document(cls, db: AsyncSession, doc_id: str) -> bool:
        """Delete document."""
        doc = await cls.get_document_by_id(db, doc_id)
        if not doc:
            raise NotFoundError("Document not found")

        kb_id = doc.kb_id
        chunk_count = doc.chunk_count or 0

        # Delete file
        try:
            if os.path.exists(doc.file_path):
                os.remove(doc.file_path)
        except Exception as e:
            log.warning(f"Failed to delete file: {doc.file_path}, error: {e}")

        await db.delete(doc)

        # Update KB counters
        if kb_id:
            kb = await db.get(KnowledgeBase, kb_id)
            if kb:
                kb.document_count = max(0, kb.document_count - 1)
                kb.total_chunks = max(0, kb.total_chunks - chunk_count)

        await db.commit()

        log.info(f"Deleted document: {doc_id}")
        return True

    @classmethod
    async def update_status(
        cls, db: AsyncSession, doc_id: str, status: str, error_message: Optional[str] = None
    ) -> None:
        """Update document status."""
        doc = await cls.get_document_by_id(db, doc_id)
        if doc:
            doc.status = status
            if error_message:
                doc.error_message = error_message
            await db.commit()

    @classmethod
    async def get_chunks(
        cls, db: AsyncSession, doc_id: str, skip: int = 0, limit: int = 100
    ) -> List[DocumentChunk]:
        """Get document chunks. Content is stored directly in the chunk row."""
        result = await db.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc_id)
            .order_by(DocumentChunk.chunk_index)
            .offset(skip)
            .limit(limit)
        )
        return result.scalars().all()
