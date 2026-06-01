"""
Knowledge base API routes.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.exceptions import NotFoundError, AuthorizationError
from core.logging import log
from schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseResponse,
)
from schemas.user import UserResponse
from knowledge import KnowledgeBaseService
from .auth import get_current_user

router = APIRouter()


@router.get("", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """List knowledge bases."""
    kbs = await KnowledgeBaseService.get_kbs(
        db, current_user.id, skip=skip, limit=limit
    )
    return [KnowledgeBaseResponse.model_validate(kb) for kb in kbs]


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    kb_data: KnowledgeBaseCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Create knowledge base."""
    kb = await KnowledgeBaseService.create_kb(db, current_user.id, kb_data)
    return KnowledgeBaseResponse.model_validate(kb)


@router.delete("/{kb_id}")
async def delete_knowledge_base(
    kb_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserResponse = Depends(get_current_user),
):
    """Delete knowledge base."""
    try:
        await KnowledgeBaseService.delete_kb(db, kb_id, current_user.id)
        return {"success": True, "message": "Knowledge base deleted"}
    except NotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Knowledge base not found")
    except AuthorizationError:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    except Exception as e:
        log.error(f"Failed to delete knowledge base: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
