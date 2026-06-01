"""
Web page models for persistent web content storage.
"""
from sqlalchemy import Column, String, Text, Integer, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from core.database import Base


class WebPage(Base):
    """Web page content model."""

    __tablename__ = "web_pages"

    id = Column(String(36), primary_key=True)
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    # URL info
    url = Column(String(2000), nullable=False, index=True)
    domain = Column(String(200), nullable=False, index=True)
    title = Column(String(500), nullable=True)

    # Content
    content = Column(Text, nullable=False, default="")
    content_hash = Column(String(64), nullable=True)  # SHA256 of content for change detection

    # Status
    status = Column(String(20), default="pending")  # pending, completed, error

    # Chunk info
    chunk_count = Column(Integer, default=0)

    # Error info
    error_message = Column(Text, nullable=True)

    # Timestamps
    last_fetched_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self):
        return f"<WebPage {self.id}: {self.title or self.url[:50]}>"
