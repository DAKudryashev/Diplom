from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.core.security import RequireRead
from app.services.artifact_service import ArtifactService

from app.api.responses import NOT_FOUND, INTERNAL_ERROR, UNAUTHORIZED, FORBIDDEN


router = APIRouter(tags=['Download Artifacts'], prefix='/software_modules')


def get_service(db: AsyncSession = Depends(get_db)) -> ArtifactService:
    return ArtifactService(db)


@router.get(
    "/{software_id}/artifacts/{artifact_id}/file",
    status_code=status.HTTP_200_OK,
    dependencies=[RequireRead],
    responses={
        status.HTTP_200_OK: {"description": "Artifact file stream"},
        **NOT_FOUND,
        **INTERNAL_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def download_artifact(
    software_id: int,
    artifact_id: int,
    service: ArtifactService = Depends(get_service)
):
    """
    Скачивает артефакт.
    """

    return await service.download_artifact_with_signature(
        software_id,
        artifact_id
    )

