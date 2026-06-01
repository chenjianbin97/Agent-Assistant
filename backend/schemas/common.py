"""
Common schemas.
"""
from pydantic import BaseModel
from typing import Optional, Any, Generic, TypeVar, List
from datetime import datetime

DataT = TypeVar("DataT")


class BaseResponse(BaseModel, Generic[DataT]):
    """Base response schema."""
    success: bool = True
    data: Optional[DataT] = None
    message: str = "Success"


class ErrorDetail(BaseModel):
    """Error detail schema."""
    code: str
    message: str
    details: Optional[dict] = None


class ErrorResponse(BaseModel):
    """Error response schema."""
    success: bool = False
    error: ErrorDetail
    trace_id: Optional[str] = None


class PaginationParams(BaseModel):
    """Pagination parameters."""
    page: int = 1
    page_size: int = 20
    total: int = 0


class PaginatedResponse(BaseModel, Generic[DataT]):
    """Paginated response schema."""
    items: List[DataT]
    total: int
    page: int
    page_size: int
    total_pages: int


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    version: str
    database: str
    redis: str
    qdrant: str
    timestamp: datetime
