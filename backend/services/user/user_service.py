"""
User service.
"""
import uuid
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from core.exceptions import NotFoundError, ValidationError
from models import User, Role
from schemas import UserCreate, UserUpdate, UserResponse
from .auth_service import AuthService


class UserService:
    """User service."""

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: str) -> Optional[User]:
        """Get user by ID."""
        result = await db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_by_username(db: AsyncSession, username: str) -> Optional[User]:
        """Get user by username."""
        result = await db.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_by_email(db: AsyncSession, email: str) -> Optional[User]:
        """Get user by email."""
        result = await db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    @classmethod
    async def create_user(cls, db: AsyncSession, user_data: UserCreate) -> User:
        """Create new user."""
        # Check if username exists
        existing = await cls.get_user_by_username(db, user_data.username)
        if existing:
            raise ValidationError("Username already exists")

        # Check if email exists
        existing = await cls.get_user_by_email(db, user_data.email)
        if existing:
            raise ValidationError("Email already exists")

        # Create user
        user = User(
            id=str(uuid.uuid4()),
            username=user_data.username,
            email=user_data.email,
            hashed_password=AuthService.get_password_hash(user_data.password),
            full_name=user_data.full_name,
        )

        db.add(user)
        await db.commit()
        await db.refresh(user)

        return user

    @classmethod
    async def update_user(
        cls, db: AsyncSession, user_id: str, user_data: UserUpdate
    ) -> User:
        """Update user."""
        user = await cls.get_user_by_id(db, user_id)
        if not user:
            raise NotFoundError("User not found")

        update_data = user_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(user, field, value)

        await db.commit()
        await db.refresh(user)

        return user

    @classmethod
    async def get_users(
        cls,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100,
        is_active: Optional[bool] = None,
    ) -> List[User]:
        """Get users list."""
        query = select(User)

        if is_active is not None:
            query = query.where(User.is_active == is_active)

        query = query.offset(skip).limit(limit)
        result = await db.execute(query)
        return result.scalars().all()

    @classmethod
    async def delete_user(cls, db: AsyncSession, user_id: str) -> bool:
        """Delete user (soft delete)."""
        user = await cls.get_user_by_id(db, user_id)
        if not user:
            raise NotFoundError("User not found")

        user.is_active = False
        await db.commit()

        return True
