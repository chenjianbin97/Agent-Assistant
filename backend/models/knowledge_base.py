"""
Knowledge base models.
"""
from sqlalchemy import Column, String, Text, Integer, Boolean, DateTime, ForeignKey, Table, Float
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from pgvector.sqlalchemy import Vector, SPARSEVEC
from core.database import Base


kb_permissions = Table(
    "kb_permissions",
    Base.metadata,
    Column("kb_id", String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("permission", String(20), nullable=False),  # read, write, admin
)


class KnowledgeBase(Base):
    """Knowledge base model."""

    __tablename__ = "knowledge_bases"

    id = Column(String(36), primary_key=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    is_public = Column(Boolean, default=False)
    embedding_model = Column(String(100), default="text-embedding-3-small")
    chunk_size = Column(Integer, default=512)
    chunk_overlap = Column(Integer, default=50)
    status = Column(String(20), default="active")  # active, processing, error
    document_count = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    owner = relationship("User")
    documents = relationship("Document", back_populates="knowledge_base", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<KnowledgeBase {self.name}>"


class Document(Base):
    """Document model."""

    __tablename__ = "documents"

    id = Column(String(36), primary_key=True)
    kb_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, nullable=False)
    file_type = Column(String(50), nullable=False)  # pdf, docx, md, txt
    mime_type = Column(String(100), nullable=True)
    status = Column(String(20), default="pending")  # pending, processing, completed, error
    error_message = Column(Text, nullable=True)
    chunk_count = Column(Integer, default=0)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Relationships
    knowledge_base = relationship("KnowledgeBase", back_populates="documents")
    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Document {self.filename}>"


class DocumentChunk(Base):
    """Document chunk model — metadata, content, dense vector, and tsvector all in one row."""

    __tablename__ = "document_chunks"

    id = Column(String(36), primary_key=True)
    document_id = Column(String(36), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    kb_id = Column(String(36), ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=True, index=True)  # SHA256 for deduplication
    embedding = Column(Vector(1024), nullable=True)  # pgvector dense vector
    embedding_sparse = Column(SPARSEVEC(250000), nullable=True)  # pgvector sparse vector (bge-m3)
    tsvector_content = Column(Text, nullable=True)  # jieba-tokenized text for to_tsvector('simple', ...)
    chunk_index = Column(Integer, nullable=False)
    start_pos = Column(Integer, nullable=True)
    end_pos = Column(Integer, nullable=True)
    token_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    document = relationship("Document", back_populates="chunks")

    def __repr__(self):
        return f"<DocumentChunk {self.document_id}:{self.chunk_index}>"
