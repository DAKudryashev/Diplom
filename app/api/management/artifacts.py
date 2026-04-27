from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.artifact_service import ArtifactService


router = APIRouter(tags=['Download Artifacts'])


def get_service(db: AsyncSession = Depends(get_db)) -> ArtifactService:
    return ArtifactService(db)


@router.get(
    "/software_modules/{software_id}/artifacts/{artifact_id}/file",
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Artifact file stream"},
        404: {"description": "Artifact or file not found"},
        500: {"description": "Unexpected storage configuration"},
    },
)
async def download_artifact(
    software_id: int,
    artifact_id: int,
    service: ArtifactService = Depends(get_service)
):
    """
    Скачивает артефакт.
    """

    return await service.download_for_management(
        software_id,
        artifact_id
    )

