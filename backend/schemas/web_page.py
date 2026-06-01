"""
Web page schemas.
"""
from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, List
from datetime import datetime


class WebPageFetchRequest(BaseModel):
    """Request to fetch a web page."""
    url: str = Field(..., description="URL to fetch", max_length=2000)


class WebPageResponse(BaseModel):
    """Web page response schema."""
    id: str
    url: str
    domain: str
    title: Optional[str] = None
    content_preview: Optional[str] = Field(None, max_length=300)
    status: str
    chunk_count: int = 0
    error_message: Optional[str] = None
    last_fetched_at: Optional[datetime] = None
    created_at: datetime


class WebPageDetailResponse(BaseModel):
    """Detailed web page response with full content."""
    id: str
    url: str
    domain: str
    title: Optional[str] = None
    content: str
    status: str
    chunk_count: int = 0
    error_message: Optional[str] = None
    last_fetched_at: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class WebPageListResponse(BaseModel):
    """Paginated web page list response."""
    total: int
    web_pages: List[WebPageResponse]


class WebPageQueryParams(BaseModel):
    """Query params for web pages."""
    domain: Optional[str] = None
    status: Optional[str] = None
    limit: int = Field(default=20, le=100)
    offset: int = Field(default=0, ge=0)
