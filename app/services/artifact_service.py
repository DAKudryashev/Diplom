from fastapi import HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.target import TargetORM
from app.repositories.artifact import ArtifactRepository
from app.repositories.action import ActionRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.services.artifact_storage import StorageFactory


class ArtifactService:
    """Сервис с бизнес-логикой вокруг ArtifactORM"""
    def __init__(self, db: AsyncSession):
        self.db = db
        self.artifact_repo = ArtifactRepository(db)
        self.action_repo = ActionRepository(db)
        self.distribution_repo = DistributionSetRepository(db)


    # --Helpers--

    @staticmethod
    def _ensure_controller_access(
        target: TargetORM,
        controller_id: str,
    ) -> None:
        """
        Resource hiding.
        """

        if target.controller_id != controller_id:
            raise HTTPException(
                status_code=404,
                detail="Controller not found",
            )


    @staticmethod
    def _build_download_response(artifact):
        """
        Возвращает FileResponse / StreamingResponse.
        """

        storage = StorageFactory.get_storage()

        if settings.STORAGE_KIND == "local":
            file_path = settings.BASE_DIR / artifact.storage_path

            if not file_path.exists():
                raise HTTPException(
                    status_code=404,
                    detail="File not found",
                )

            return FileResponse(
                path=file_path,
                filename=artifact.filename,
                media_type="application/octet-stream",
            )

        if settings.STORAGE_KIND == "s3":
            # Проксируем файл из S3
            return StreamingResponse(
                storage.get_file_stream(artifact.storage_path),
                media_type="application/octet-stream",
                headers={
                    "Content-Disposition":
                        f'attachment; filename="{artifact.filename}"'
                },
            )

        raise HTTPException(
            status_code=500,
            detail="Unexpected storage kind",
        )


    # -- Management--
    async def download_for_management(
        self,
        software_id: int,
        artifact_id: int,
    ) -> FileResponse | StreamingResponse:
        """
        Скачивание артефакта из Management API.
        """

        artifact = await self.artifact_repo.get_by_id_and_software_id(
            artifact_id,
            software_id,
        )

        if not artifact:
            raise HTTPException(
                status_code=404,
                detail="Artifact not found or does not belong to this software module",
            )

        return self._build_download_response(artifact)


    # --DDI--
    async def download_for_controller(
        self,
        target: TargetORM,
        controller_id: str,
        software_id: int,
        artifact_id: int,
    ) -> FileResponse | StreamingResponse:
        """
        Скачивание артефакта устройством из DDI API.
        """

        self._ensure_controller_access(
            target=target,
            controller_id=controller_id,
        )

        artifact = await self.artifact_repo.get_with_software_module(
            artifact_id
        )
        if not artifact:
            raise HTTPException(
                status_code=404,
                detail="Artifact not found",
            )

        if artifact.software_module.id != software_id:
            raise HTTPException(
                404,
                "Artifact not found for this software module",
            )

        if target.assigned_distribution_set_id is None:
            raise HTTPException(
                status_code=403,
                detail="No distribution set assigned to this target",
            )

        distribution = await self.distribution_repo.get_with_software_modules(
            target.assigned_distribution_set_id
        )

        if not distribution:
            raise HTTPException(
                status_code=403,
                detail="Assigned distribution set not found",
            )

        if artifact.software_module not in distribution.software_modules:
            raise HTTPException(
                status_code=403,
                detail="Software module not part of assigned distribution set",
            )

        active_action = await self.action_repo.get_active_for_controller(
            target_id=target.id,
            distribution_id=target.assigned_distribution_set_id,
        )

        if not active_action:
            raise HTTPException(
                status_code=403,
                detail="No active action that allows download",
            )

        return self._build_download_response(artifact)


