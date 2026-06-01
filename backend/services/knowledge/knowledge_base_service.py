"""
Knowledge base service.
"""
import uuid
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, func
from core.exceptions import NotFoundError, ValidationError, AuthorizationError
from core.logging import log
from models import KnowledgeBase, User, kb_permissions
from schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate, KnowledgeBaseResponse


class KnowledgeBaseService:
    """Knowledge base service."""

    @staticmethod
    async def get_kb_by_id(db: AsyncSession, kb_id: str) -> Optional[KnowledgeBase]:
        """Get knowledge base by ID."""
        result = await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        )
        return result.scalar_one_or_none()

    @classmethod
    async def create_kb(
        cls, db: AsyncSession, user_id: str, kb_data: KnowledgeBaseCreate
    ) -> KnowledgeBase:
        """Create knowledge base."""
        kb = KnowledgeBase(
            id=str(uuid.uuid4()),
            name=kb_data.name,
            description=kb_data.description,
            owner_id=user_id,
            is_public=kb_data.is_public,
            embedding_model=kb_data.embedding_model,
            chunk_size=kb_data.chunk_size,
            chunk_overlap=kb_data.chunk_overlap,
        )

        db.add(kb)
        await db.commit()
        await db.refresh(kb)

        log.info(f"Created knowledge base: {kb.name} (ID: {kb.id})")
        return kb

    @classmethod
    async def update_kb(
        cls,
        db: AsyncSession,
        kb_id: str,
        user_id: str,
        kb_data: KnowledgeBaseUpdate,
    ) -> KnowledgeBase:
        """Update knowledge base."""
        kb = await cls.get_kb_by_id(db, kb_id)
        if not kb:
            raise NotFoundError("Knowledge base not found")

        # Check permission
        if kb.owner_id != user_id:
            raise AuthorizationError("Permission denied")

        update_data = kb_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(kb, field, value)

        await db.commit()
        await db.refresh(kb)

        log.info(f"Updated knowledge base: {kb.name} (ID: {kb.id})")
        return kb

    @classmethod
    async def delete_kb(cls, db: AsyncSession, kb_id: str, user_id: str) -> bool:
        """Delete knowledge base."""
        kb = await cls.get_kb_by_id(db, kb_id)
        if not kb:
            raise NotFoundError("Knowledge base not found")

        # Check permission
        if kb.owner_id != user_id:
            raise AuthorizationError("Permission denied")

        await db.delete(kb)
        await db.commit()

        log.info(f"Deleted knowledge base: {kb_id}")
        return True

    @classmethod
    async def get_kbs(
        cls,
        db: AsyncSession,
        user_id: str,
        skip: int = 0,
        limit: int = 100,
        include_public: bool = True,
    ) -> List[KnowledgeBase]:
        """Get knowledge bases accessible by user."""
        # Query user's own knowledge bases
        query = select(KnowledgeBase).where(
            and_(
                KnowledgeBase.owner_id == user_id,
                KnowledgeBase.status != "deleted",
            )
        )

        result = await db.execute(query)
        user_kbs = result.scalars().all()

        if include_public:
            # Also get public knowledge bases
            public_query = select(KnowledgeBase).where(
                and_(
                    KnowledgeBase.is_public == True,
                    KnowledgeBase.status != "deleted",
                    KnowledgeBase.owner_id != user_id,  # Exclude user's own KBs
                )
            )
            result = await db.execute(public_query)
            public_kbs = result.scalars().all()
            # Combine and deduplicate
            all_kbs = {kb.id: kb for kb in user_kbs}
            for kb in public_kbs:
                all_kbs[kb.id] = kb
            kbs = list(all_kbs.values())
        else:
            kbs = list(user_kbs)

        # Apply pagination
        return kbs[skip : skip + limit]

    @classmethod
    async def update_document_count(
        cls, db: AsyncSession, kb_id: str, delta: int = 1
    ) -> None:
        """Update document count."""
        kb = await cls.get_kb_by_id(db, kb_id)
        if kb:
            kb.document_count += delta
            await db.commit()
