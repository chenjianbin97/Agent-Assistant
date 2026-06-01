"""
Web page API routes.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.logging import log
from schemas import (
    WebPageFetchRequest,
    WebPageResponse,
    WebPageDetailResponse,
    WebPageListResponse,
)
from schemas.user import UserResponse
from services import WebPageService
from .auth import get_current_user

router = APIRouter()
web_page_service = WebPageService()


@router.post("/fetch", response_model=WebPageResponse)
async def fetch_web_page(
    request: WebPageFetchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Fetch a web page from URL and extract its content.

    Extracts clean text content, removes ads and navigation,
    then chunks and stores in Qdrant for RAG retrieval.
    """
    try:
        web_page = await web_page_service.fetch_web_page(
            db=db,
            url=request.url,
            owner_id=current_user.id,
        )
        return WebPageResponse(
            id=web_page.id,
            url=web_page.url,
            domain=web_page.domain,
            title=web_page.title,
            content_preview=web_page.content[:300] if web_page.content else None,
            status=web_page.status,
            chunk_count=web_page.chunk_count,
            error_message=web_page.error_message,
            last_fetched_at=web_page.last_fetched_at,
            created_at=web_page.created_at,
        )
    except Exception as e:
        log.error(f"Failed to fetch web page: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch web page: {str(e)}",
        )


@router.post("/refresh/{web_page_id}", response_model=WebPageResponse)
async def refresh_web_page(
    web_page_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Refresh a web page by re-fetching its content.

    Re-downloads the page, re-extracts content, updates chunks in Qdrant.
    """
    try:
        web_page = await web_page_service.refresh_web_page(
            db=db,
            web_page_id=web_page_id,
            owner_id=current_user.id,
        )
        return WebPageResponse(
            id=web_page.id,
            url=web_page.url,
            domain=web_page.domain,
            title=web_page.title,
            content_preview=web_page.content[:300] if web_page.content else None,
            status=web_page.status,
            chunk_count=web_page.chunk_count,
            error_message=web_page.error_message,
            last_fetched_at=web_page.last_fetched_at,
            created_at=web_page.created_at,
        )
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to refresh this web page",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        log.error(f"Failed to refresh web page: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to refresh web page: {str(e)}",
        )


@router.delete("/{web_page_id}")
async def delete_web_page(
    web_page_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Delete a web page and its associated vectors from Qdrant.
    """
    try:
        await web_page_service.delete_web_page(
            db=db,
            web_page_id=web_page_id,
            owner_id=current_user.id,
        )
        return {"message": "Web page deleted successfully"}
    except PermissionError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this web page",
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(e),
        )
    except Exception as e:
        log.error(f"Failed to delete web page: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete web page: {str(e)}",
        )


@router.get("/{web_page_id}", response_model=WebPageDetailResponse)
async def get_web_page(
    web_page_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Get detailed information about a specific web page including full content.
    """
    web_page = await web_page_service.get_web_page_by_id(db, web_page_id)
    if not web_page:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Web page not found",
        )
    if web_page.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this web page",
        )

    return WebPageDetailResponse(
        id=web_page.id,
        url=web_page.url,
        domain=web_page.domain,
        title=web_page.title,
        content=web_page.content,
        status=web_page.status,
        chunk_count=web_page.chunk_count,
        error_message=web_page.error_message,
        last_fetched_at=web_page.last_fetched_at,
        created_at=web_page.created_at,
        updated_at=web_page.updated_at,
    )


@router.get("", response_model=WebPageListResponse)
async def list_web_pages(
    domain: str = Query(None, description="Filter by domain"),
    status: str = Query(None, description="Filter by status"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    List web pages for the current user with optional filters.
    """
    web_pages, total = await web_page_service.list_web_pages(
        db=db,
        owner_id=current_user.id,
        domain=domain,
        status=status,
        limit=limit,
        offset=offset,
    )

    return WebPageListResponse(
        total=total,
        web_pages=[
            WebPageResponse(
                id=wp.id,
                url=wp.url,
                domain=wp.domain,
                title=wp.title,
                content_preview=wp.content[:300] if wp.content else None,
                status=wp.status,
                chunk_count=wp.chunk_count,
                error_message=wp.error_message,
                last_fetched_at=wp.last_fetched_at,
                created_at=wp.created_at,
            )
            for wp in web_pages
        ],
    )
