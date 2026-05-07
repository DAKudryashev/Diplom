from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
import os

# Создаём папку secrets, если её нет
os.makedirs("secrets", exist_ok=True)

# Генерируем приватный ключ
private_key = ed25519.Ed25519PrivateKey.generate()

# Сохраняем приватный ключ в PEM
with open("secrets/private.pem", "wb") as f:
    f.write(private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption()
    ))

# Извлекаем публичный ключ
public_key = private_key.public_key()

# Сохраняем публичный ключ в PEM
with open("secrets/public.pem", "wb") as f:
    f.write(public_key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    ))

print("Keys generated in ./secrets/")