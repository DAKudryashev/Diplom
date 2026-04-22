from __future__ import annotations

import secrets
from fastapi import HTTPException, status, Request
from passlib.context import CryptContext

# Use PBKDF2-SHA256 for portability (no native deps) and to avoid bcrypt's 72-byte limit.
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def generate_device_token() -> str:
    """32-bit token for device auth"""
    return secrets.token_urlsafe(32)


def hash_token(token: str):
    """safety token storage"""
    return pwd_context.hash(token)


def verify_token(plain_token: str, hashed_token: str) -> bool:
    """Verify a plain token against its hash."""
    return pwd_context.verify(plain_token, hashed_token)


# Для первого этапа, пока храним токен в открытом виде, используем простое сравнение.
def extract_device_token_from_header(authorization: str | None) -> str:
    """Extract token from Authorization header (scheme: TargetToken)."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
            headers={"WWW-Authenticate": "TargetToken"},
        )
    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "targettoken":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected 'TargetToken <token>'",
            headers={"WWW-Authenticate": "TargetToken"},
        )
    return parts[1]