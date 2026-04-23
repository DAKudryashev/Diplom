from __future__ import annotations

import secrets
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.db.session import get_db
from app.models.target import TargetORM


# Используется PBKDF2 без нативных зависимостей
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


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


# # Для первого этапа, пока храним токен в открытом виде, используем простое сравнение.
# def extract_device_token_from_header(authorization: str | None) -> str:
#     """Extract token from Authorization header (scheme: TargetToken)."""
#     if not authorization:
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Missing Authorization header",
#             headers={"WWW-Authenticate": "TargetToken"},
#         )
#     parts = authorization.split()
#     if len(parts) != 2 or parts[0].lower() != "targettoken":
#         raise HTTPException(
#             status_code=status.HTTP_401_UNAUTHORIZED,
#             detail="Invalid Authorization header format. Expected 'TargetToken <token>'",
#             headers={"WWW-Authenticate": "TargetToken"},
#         )
#     return parts[1]


# async def get_target_by_controller_id(
#     controller_id: str,
#     db: AsyncSession = Depends(get_db)
# ) -> TargetORM:
#     """В будущем выносится в отдельный файл"""
#     stmt = select(TargetORM).where(
#         TargetORM.controller_id == controller_id,
#         TargetORM.deleted == False
#     )
#
#     target = (await db.execute(stmt)).scalar_one_or_none()
#
#     if not target:
#         raise HTTPException(
#             status_code=status.HTTP_404_NOT_FOUND,
#             detail="Target not found"
#         )
#
#     return target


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