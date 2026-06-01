"""
Authentication API routes.
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.exceptions import AuthenticationError
from schemas import UserCreate, UserResponse, TokenResponse, UserLogin
from services import AuthService, UserService
from core.config import get_settings

router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


_GUEST_USER = UserResponse(
    id="guest-user",
    username="guest",
    email="guest@example.com",
    full_name="Guest",
    is_active=True,
    is_superuser=True,
    avatar_url=None,
    created_at=datetime.now(timezone.utc),
    last_login=None,
)


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Get current user from token.

    个人使用模式：识别 guest-token 时直接返回访客用户，跳过数据库验证。
    """
    settings = get_settings()
    if token == "guest-token" and settings.allow_guest_login:
        # 确保 guest 用户存在于数据库中（外键约束需要）
        user = await UserService.get_user_by_id(db, "guest-user")
        if not user:
            from models import User
            user = User(
                id="guest-user",
                username="guest",
                email="guest@example.com",
                # 硬编码哈希，避免 passlib/bcrypt 版本兼容问题（guest 不验证密码）
                hashed_password="$2b$12$EixZaYVK1fsbw1ZfbX3OXePaWxn96p36WQoeG6Lruj3vjPGga31lW",
                full_name="Guest",
                is_active=True,
                is_superuser=True,
            )
            db.add(user)
            await db.commit()
        return _GUEST_USER

    payload = AuthService.decode_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )

    user = await UserService.get_user_by_id(db, user_id)
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    return UserResponse.model_validate(user)


def _extract_user_id_from_token(token: str) -> str:
    """从 token 中提取 user_id（不验证签名，用于 token 过期时 flush buffer）"""
    try:
        import base64
        import json
        # JWT format: header.payload.signature
        parts = token.split('.')
        if len(parts) != 3:
            return None
        # Decode payload (second part)
        payload = parts[1]
        # Add padding if needed
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += '=' * padding
        decoded = base64.urlsafe_b64decode(payload)
        data = json.loads(decoded)
        return data.get('sub')
    except Exception:
        return None


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(user_data: UserCreate, db: AsyncSession = Depends(get_db)):
    """Register new user."""
    user = await UserService.create_user(db, user_data)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    """User login."""
    try:
        user = await AuthService.authenticate_user(
            db, UserLogin(username=form_data.username, password=form_data.password)
        )
        return await AuthService.create_tokens(user)
    except AuthenticationError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: UserResponse = Depends(get_current_user)):
    """Get current user info."""
    return current_user


@router.post("/logout")
async def logout(
    current_user: UserResponse = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """User logout."""
    return {"status": "ok"}
