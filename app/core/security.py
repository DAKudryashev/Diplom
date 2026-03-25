from __future__ import annotations

import secrets

from passlib.context import CryptContext

# Use PBKDF2-SHA256 for portability (no native deps) and to avoid bcrypt's 72-byte limit.
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")


def generate_device_token() -> str:
    """32-bit token for device auth"""
    return secrets.token_urlsafe(32)

def hash_token(token: str):
    """safety token storage"""
    return pwd_context.hash(token)