import hashlib
import os
from pathlib import Path
import aiofiles
from fastapi import UploadFile

from app.core.config import settings
from app.models.artifact import ArtifactORM


class ArtifactStorage:
    @staticmethod
    async def save_file(file: UploadFile, artifact_id: str) -> dict:
        """
        Сохраняет файл, возвращает метаданные: original_filename, storage_path, size, sha256
        """
        # Оригинальное имя файла (очищаем от опасных символов)
        safe_original = file.filename.replace("/", "_").replace("\\", "_")

        # Формируем уникальное имя для диска: можно использовать artifact_id + расширение
        ext = os.path.splitext(safe_original)[1]  # включая точку, например ".bin"
        disk_filename = f"{artifact_id}{ext}"  # например, "a1b2c3.bin"

        # Полный путь в хранилище
        storage_dir = Path(settings.artifacts_dir)
        storage_dir.mkdir(parents=True, exist_ok=True)
        file_path = storage_dir / disk_filename

        # Сохраняем файл и вычисляем хеш
        sha256_hash = hashlib.sha256()
        size = 0
        async with aiofiles.open(file_path, "wb") as buffer:
            while chunk := await file.read(8192):
                await buffer.write(chunk)
                sha256_hash.update(chunk)
                size += len(chunk)

        # with open(file_path, "wb") as buffer:
        #     while chunk := await file.read(8192):
        #         buffer.write(chunk)
        #         sha256_hash.update(chunk)
        #         size += len(chunk)

        return {
            "original_filename": safe_original,
            "storage_path": str(file_path),
            "size": size,
            "sha256": sha256_hash.hexdigest(),
        }

    @staticmethod
    def delete_file_by_path(path: str):
        file_path = settings.BASE_DIR / Path(path)
        if file_path.exists():
            file_path.unlink()

    @staticmethod
    def delete_artifact_file(artifact: ArtifactORM):
        """Удаляет физический файл артефакта."""
        file_path = settings.BASE_DIR / artifact.storage_path
        if file_path.exists():
            file_path.unlink()

    @staticmethod
    def delete_artifact_files(artifacts: list[ArtifactORM]):
        """Удаляет файлы для списка артефактов."""
        for artifact in artifacts:
            ArtifactStorage.delete_artifact_file(artifact)
