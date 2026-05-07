from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from app.core.config import settings


def sign_file(file_path: Path) -> bytes:
    """Подписывает файл приватным ключом"""
    with open(settings.SIGNATURE_PRIVATE_KEY_PATH, "rb") as key_file:
        private_key = serialization.load_pem_private_key(key_file.read(), password=None)
    with open(file_path, "rb") as f:
        data = f.read()
    return private_key.sign(data)


def verify_signature(file_path: Path, signature: bytes) -> bool:
    """Проверяет подпись публичным ключом"""
    try:
        with open(settings.SIGNATURE_PUBLIC_KEY_PATH, "rb") as key_file:
            public_key = serialization.load_pem_public_key(key_file.read())
        with open(file_path, "rb") as f:
            data = f.read()
        public_key.verify(signature, data)
        return True
    except InvalidSignature:
        return False