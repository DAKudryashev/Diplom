import zipfile
import io
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.target import TargetORM
from app.models.artifact import ArtifactORM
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
    async def _build_download_response(artifact: ArtifactORM) -> StreamingResponse:
        """
        Возвращает StreamingResponse.
        """

        # Чтение основного файла
        storage = StorageFactory.get_storage()
        if settings.STORAGE_KIND == "local":
            file_path = settings.BASE_DIR / artifact.storage_path
            if not file_path.exists():
                raise HTTPException(404, "File not found")
            with open(file_path, "rb") as f:
                file_data = f.read()
        elif settings.STORAGE_KIND == "s3":
            stream = storage.get_file_stream(artifact.storage_path)
            file_data = b""
            async for chunk in stream:
                file_data += chunk
        else:
            raise HTTPException(
                status_code=500,
                detail="Unexpected storage kind",
            )

        # Чтение подписи
        if not artifact.signature_path:
            raise HTTPException(404, "Signature not found")
        if settings.STORAGE_KIND == "local":
            sig_path = settings.BASE_DIR / artifact.signature_path
            if not sig_path.exists():
                raise HTTPException(404, "Signature file not found")
            with open(sig_path, "rb") as f:
                sig_data = f.read()
        elif settings.STORAGE_KIND == "s3":
            stream = storage.get_file_stream(artifact.signature_path)
            sig_data = b""
            async for chunk in stream:
                sig_data += chunk
        else:
            raise HTTPException(
                status_code=500,
                detail="Unexpected storage kind",
            )

        # Формирование ZIP
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr(artifact.filename, file_data)
            zip_file.writestr(f"{artifact.filename}.sig", sig_data)
        zip_buffer.seek(0)

        return StreamingResponse(
            zip_buffer,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{artifact.filename}.zip"'}
        )


    # --Management--
    async def download_artifact_with_signature(
            self,
            software_id: int,
            artifact_id: int,
    ) -> StreamingResponse:
        artifact = await self.artifact_repo.get_by_id_and_software_id(artifact_id, software_id)
        if not artifact:
            raise HTTPException(404, "Artifact not found")
        return await self._build_download_response(artifact)

    # --DDI--
    async def download_artifact_package_for_controller(
            self,
            target: TargetORM,
            controller_id: str,
            software_id: int,
            artifact_id: int,
    ) -> StreamingResponse:
        self._ensure_controller_access(target, controller_id)

        artifact = await self.artifact_repo.get_with_software_module(artifact_id)
        if not artifact or artifact.software_module.id != software_id:
            raise HTTPException(404, "Artifact not found")

        if target.assigned_distribution_set_id is None:
            raise HTTPException(403, "No distribution set assigned")

        distribution = await self.distribution_repo.get_with_software_modules(target.assigned_distribution_set_id)
        if not distribution or artifact.software_module not in distribution.software_modules:
            raise HTTPException(403, "Software module not part of assigned distribution set")

        active_action = await self.action_repo.get_active_for_controller(
            target_id=target.id,
            distribution_id=target.assigned_distribution_set_id,
        )
        if not active_action:
            raise HTTPException(403, "No active action that allows download")

        return await self._build_download_response(artifact)


