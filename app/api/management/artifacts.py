import uuid
from fastapi import APIRouter, status, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.artifact import ArtifactORM
from app.db.session import get_db
from app.core.config import settings
from app.services.artifact_storage import StorageFactory


router = APIRouter(tags=['Download Artifacts'])


@router.get('/rest/v1/software_modules/{software_id}/artifacts/{artifact_id}/file',
            status_code=status.HTTP_200_OK)
async def download_artifact(
    software_id: uuid.UUID,
    artifact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db)
):
    stmt = select(ArtifactORM).where(
        ArtifactORM.id == artifact_id,
        ArtifactORM.software_module_id == software_id
    )
    result = await db.execute(stmt)
    artifact = result.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail="Artifact not found or does not belong to this software module")

    storage = StorageFactory.get_storage()
    if settings.STORAGE_KIND == "local":
        file_path = settings.BASE_DIR / artifact.storage_path
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found")
        return FileResponse(
            path=file_path,
            filename=artifact.filename,
            media_type="application/octet-stream"
        )

    elif settings.STORAGE_KIND == "s3":
        # Проксируем файл из S3
        return StreamingResponse(
            storage.get_file_stream(artifact.storage_path),
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{artifact.filename}"'}
        )

    else:
        raise HTTPException(status_code=500, detail="Unexpected storage kind given")

