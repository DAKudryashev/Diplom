from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt

from app.core.config import settings
from app.db.session import get_db

from app.models.target import TargetORM
from app.models.user import UserORM


# Хеширование, используется PBKDF2 без нативных зависимостей
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


# --Device Auth--

def generate_device_token() -> str:
    """Генерация токена устройства"""
    return secrets.token_urlsafe(32)


def hash_token(token: str):
    """Хэш токена для хранения в БД"""
    return pwd_context.hash(token)


def verify_token(plain_token: str, hashed_token: str) -> bool:
    """Проверка токена устройства"""
    return pwd_context.verify(plain_token, hashed_token)


class TargetTokenAuth(HTTPBearer):
    """
        В Swagger отображается как TargetToken.
        По факту клиент отправляет Authorization: Bearer <token>
        """
    def __init__(self, auto_error: bool = True):
        super().__init__(
            auto_error=auto_error,
            scheme_name="TargetToken"
        )

    async def __call__(self, request: Request) -> str:
        credentials: HTTPAuthorizationCredentials = await super().__call__(request)

        if not credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing Authorization header",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication scheme",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return credentials.credentials


target_token_auth = TargetTokenAuth()


async def authenticate_device(
    token: str = Depends(target_token_auth),
    db: AsyncSession = Depends(get_db)
) -> TargetORM:
    """Device Authentification for DDI API"""
    stmt = select(TargetORM).where(
        TargetORM.security_token_hash == token,
        TargetORM.deleted == False
    )
    result = await db.execute(stmt)
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device token",
            headers={"WWW-Authenticate": "TargetToken"},
        )
    return target


# --User Auth (JWT)--

http_bearer = HTTPBearer(auto_error=False)


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """Создание Bearer токена доступа для аутентификации пользователей"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm="HS256")


def create_refresh_token() -> str:
    return secrets.token_urlsafe(64)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(http_bearer),
    db: AsyncSession = Depends(get_db)
) -> UserORM:
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=["HS256"])
        user_id = int(payload.get("sub"))
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid token")
    result = await db.execute(select(UserORM).where(UserORM.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def require_role(required_role: str):
    async def role_checker(current_user: UserORM = Depends(get_current_user)):
        if current_user.role.value == "write":
            return current_user
        if current_user.role.value == "read" and required_role == "read":
            return current_user
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    return role_checker


RequireRead = Depends(require_role("read"))
RequireWrite = Depends(require_role("write"))

