from abc import ABC, abstractmethod
import hashlib
import os
import io
import tempfile
from pathlib import Path
import aiofiles
import asyncio
import boto3
from botocore.exceptions import ClientError
from fastapi import UploadFile

from app.core.config import settings
from app.core.signature import sign_file


class BaseStorage(ABC):
    @abstractmethod
    async def save_file(self, file: UploadFile, artifact_id: str) -> dict:
        """Сохраняет файл, возвращает словарь с метаданными"""
        pass

    @abstractmethod
    async def delete_file(self, storage_path: str):
        """Удаляет файл по его storage_path."""
        pass

    @abstractmethod
    def get_download_url(self, storage_path: str) -> str:
        """Возвращает URL для скачивания (для S3 – presigned URL, для local – относительный путь)."""
        pass

    @abstractmethod
    async def save_signature(self, file_path: Path, artifact_id: str) -> str:
        """Генерирует подпись файла и сохраняет её, возвращает storage_path подписи."""
        pass


class LocalStorage(BaseStorage):
    async def save_file(self, file: UploadFile, artifact_id: str) -> dict:
        safe_original = file.filename.replace("/", "_").replace("\\", "_")
        ext = os.path.splitext(safe_original)[1]
        disk_filename = f"{artifact_id}{ext}"

        storage_dir = settings.BASE_DIR / settings.LOCAL_STORAGE_PATH
        storage_dir.mkdir(parents=True, exist_ok=True)
        file_path = storage_dir / disk_filename

        sha256_hash = hashlib.sha256()
        size = 0
        async with aiofiles.open(file_path, "wb") as buffer:
            while chunk := await file.read(8192):
                await buffer.write(chunk)
                sha256_hash.update(chunk)
                size += len(chunk)

        signature_path = await self.save_signature(file_path, artifact_id)

        storage_path = str(file_path.relative_to(settings.BASE_DIR))
        return {
            "original_filename": safe_original,
            "storage_path": storage_path,
            "size": size,
            "sha256": sha256_hash.hexdigest(),
            "signature_path": signature_path,
        }

    async def delete_file(self, storage_path: str):
        file_path = settings.BASE_DIR / storage_path
        if file_path.exists():
            await asyncio.to_thread(file_path.unlink)

    def get_download_url(self, storage_path: str) -> str:
        # Для локального возвращаем относительный путь, который позже дополнится в эндпоинте
        return storage_path

    async def save_signature(self, file_path: Path, artifact_id: str) -> str:
        signature = sign_file(file_path)
        ext = os.path.splitext(file_path)[1]  # например .bin
        signature_filename = f"{artifact_id}{ext}.sig"
        storage_dir = settings.BASE_DIR / settings.LOCAL_STORAGE_PATH
        signature_path = storage_dir / signature_filename
        async with aiofiles.open(signature_path, "wb") as f:
            await f.write(signature)
        return str(signature_path.relative_to(settings.BASE_DIR))


class S3Storage(BaseStorage):
    def __init__(self):
        self.client = boto3.client(
            service_name='s3',
            endpoint_url=settings.S3_ENDPOINT_URL,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
        )
        self.bucket = settings.S3_BUCKET_NAME

    async def save_file(self, file: UploadFile, artifact_id: str) -> dict:
        safe_original = file.filename.replace("/", "_").replace("\\", "_")
        ext = os.path.splitext(safe_original)[1]
        key = f"artifacts/{artifact_id}{ext}"   # структура ключа в бакете

        sha256_hash = hashlib.sha256()
        size = 0

        with tempfile.NamedTemporaryFile(delete=False) as tmp:
            temp_path = Path(tmp.name)

        try:
            # Запись во временный файл с хешированием
            async with aiofiles.open(temp_path, "wb") as buffer:
                while chunk := await file.read(8192):
                    await buffer.write(chunk)
                    sha256_hash.update(chunk)
                    size += len(chunk)

            # Загрузка в S3
            with open(temp_path, "rb") as data:
                self.client.upload_fileobj(data, self.bucket, key)

            signature_path = await self.save_signature(temp_path, artifact_id)

        finally:
            # Удаляем временный файл
            if temp_path.exists():
                temp_path.unlink()

        return {
            "original_filename": safe_original,
            "storage_path": key,
            "size": size,
            "sha256": sha256_hash.hexdigest(),
            "signature_path": signature_path
        }

    async def delete_file(self, storage_path: str):
        try:
            self.client.delete_object(Bucket=self.bucket, Key=storage_path)
        except ClientError as e:
            # Логируем, но не прерываем выполнение, так как файл может уже отсутствовать
            print(f"S3 delete error: {e}")

    def get_download_url(self, storage_path: str) -> str:
        # Генерируем presigned URL для GET
        try:
            url = self.client.generate_presigned_url(
                'get_object',
                Params={'Bucket': self.bucket, 'Key': storage_path},
                ExpiresIn=settings.S3_PRESIGNED_URL_EXPIRATION
            )
            return url
        except ClientError as e:
            # В случае ошибки возвращаем пустую строку или логируем
            print(f"Error generating presigned URL: {e}")
            return ""

    async def save_signature(self, file_path: Path, artifact_id: str) -> str:
        signature = sign_file(file_path)
        ext = os.path.splitext(file_path)[1]
        key = f"artifacts/{artifact_id}{ext}.sig"
        with io.BytesIO(signature) as data:
            self.client.upload_fileobj(data, self.bucket, key)
        return key


    async def get_file_stream(self, storage_path: str, chunk_size: int = 8192):
        """
        Асинхронный генератор, возвращающий содержимое файла из S3 порциями.
        Использует asyncio.to_thread для вызова синхронных методов boto3.
        """
        def _get_response():
            # Получение объекта из S3 (синхронно)
            return self.client.get_object(Bucket=self.bucket, Key=storage_path)

        try:
            # Получаем объект S3 в потоке, чтобы не блокировать цикл событий
            response = await asyncio.to_thread(_get_response)
            body = response['Body']

            while True:
                # Читаем чанк в потоке
                chunk = await asyncio.to_thread(body.read, chunk_size)
                if not chunk:
                    break
                yield chunk

        except ClientError as e:
            raise RuntimeError(f"Failed to read from S3: {e}")


class StorageFactory:
    @staticmethod
    def get_storage() -> BaseStorage:
        if settings.STORAGE_KIND == "local":
            return LocalStorage()
        elif settings.STORAGE_KIND == "s3":
            return S3Storage()
        else:
            raise ValueError(f"Unknown storage kind: {settings.STORAGE_KIND}")

