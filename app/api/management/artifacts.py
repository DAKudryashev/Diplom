import uuid
from pathlib import Path
from fastapi import APIRouter, status, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.artifact import ArtifactORM
from app.db.session import get_db
from app.core.config import settings


router = APIRouter(tags=['Download Artifacts'])

@router.get('/software_modules/{software_id}/artifacts/{artifact_id}/download', status_code=status.HTTP_200_OK)
async def download_artifact(
    software_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db)
) -> FileResponse:
    """Скачать Artifact по его ссылке"""
    statement = select(ArtifactORM).where(
        ArtifactORM.id == artifact_id,
        ArtifactORM.software_module_id == software_id
    )
    result = await db.execute(statement)
    artifact = result.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found or does not belong to this software module")

    # Строим абсолютный путь относительно корня проекта
    file_path = Path(settings.BASE_DIR) / artifact.storage_path

    # Проверяем существование файла
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found on disk")

    return FileResponse(
        path=file_path,
        filename=artifact.filename,
        media_type="application/octet-stream"
    )