from fastapi import HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.artifact import ArtifactORM
from app.models.software_module import SoftwareModuleORM

from app.repositories.software_module import SoftwareRepository
from app.repositories.artifact import ArtifactRepository
from app.repositories.action import ActionRepository
from app.repositories.software_type import SoftwareTypeRepository

from app.schemas.artifacts import ArtifactOut
from app.schemas.software_modules import (
    SoftwareModuleCreate,
    SoftwareModuleCreated,
    SoftwareModuleOut,
    SoftwareModuleUpdate,
    AssignedSoftwareType,
)
from app.schemas.software_types import SoftwareTypeOut

from app.services.artifact_storage import StorageFactory


class SoftwareModuleService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.software_repo = SoftwareRepository(db)
        self.artifact_repo = ArtifactRepository(db)
        self.action_repo = ActionRepository(db)
        self.type_repo = SoftwareTypeRepository(db)


    # --Helpers--

    async def _get_software_or_404(
        self,
        software_id: int,
        with_artifacts: bool = False,
        with_distributions: bool = False,
    ):
        if with_distributions:
            software = await self.software_repo.get_with_distributions(
                software_id
            )
        elif with_artifacts:
            software = await self.software_repo.get_with_artifacts(
                software_id
            )
        else:
            software = await self.software_repo.get(software_id)

        if not software:
            raise HTTPException(
                status_code=404,
                detail="Software Module not found",
            )

        return software


    async def _get_artifact_or_404(
        self,
        artifact_id: int,
        software_id: int,
    ):
        artifact = await self.artifact_repo.get_by_id_and_software_id(
            artifact_id,
            software_id,
        )

        if not artifact:
            raise HTTPException(
                status_code=404,
                detail=(
                    "Artifact not found or does not assigned "
                    "to this software module"
                ),
            )

        return artifact


    @staticmethod
    def _ensure_not_locked(software):
        if software.locked:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot modify locked Software Module. "
                    "It may have active Actions"
                ),
            )


    # --CRUD--

    async def create(
        self,
        payload: SoftwareModuleCreate,
        created_by: str
    ) -> SoftwareModuleCreated:
        """Создает Software Module"""

        software = SoftwareModuleORM(
            name=payload.name,
            version=payload.version,
            description=payload.description,
            created_by=created_by
        )

        self.db.add(software)
        await self.db.commit()
        await self.db.refresh(software)

        return SoftwareModuleCreated.model_validate(software)


    async def update(
        self,
        software_id: int,
        payload: SoftwareModuleUpdate,
    ) -> SoftwareModuleOut:
        """Обновляет параметры Software Module"""

        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        update_data = payload.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(software, key, value)

        await self.software_repo.touch(software_id)

        await self.db.commit()
        await self.db.refresh(software)

        return SoftwareModuleOut.model_validate(software)


    async def get_all(self) -> list[SoftwareModuleOut]:
        """Возвращает список всех Software Modules в порядке создания"""

        software_modules = (
            await self.software_repo.get_all_with_artifacts()
        )

        return [
            SoftwareModuleOut.model_validate(software)
            for software in software_modules
        ]


    async def get_by_id(
        self,
        software_id: int,
    ) -> SoftwareModuleOut:
        """Возвращает Software Module по ID"""

        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        return SoftwareModuleOut.model_validate(software)


    async def unlock(self, software_id: int) -> None:
        """
        Удаляет блокировку Software Module, если он заблокирован.
        Разблокированный модуль можно изменять.
        """

        software = await self._get_software_or_404(
            software_id,
            with_distributions=True,
        )

        if not software.locked:
            raise HTTPException(
                status_code=409,
                detail="Software module is already unlocked",
            )

        for ds in software.distribution_sets:
            if ds.locked:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Cannot unlock Software Module"
                        " that assigned to locked Distribution Set "
                        "(it may have active Actions)"
                    ),
                )

        software.locked = False

        await self.software_repo.touch(software_id)
        await self.db.commit()


    async def delete(self, software_id: int) -> None:
        """
        Удаление незаблокированного Software Module по ID
        (c рекурсивным удалением назначенных Artifacts)
        """

        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        self._ensure_not_locked(software)

        # Удаление Artifacts
        storage = StorageFactory.get_storage()

        for artifact in software.artifacts:
            try:
                await storage.delete_file(artifact.storage_path)
                if artifact.signature_path:
                    await storage.delete_file(artifact.signature_path)
            except Exception as e:
                # Логируем ошибку, не прерывая удаление остальных файлов
                print(
                    f"Error deleting file "
                    f"{artifact.storage_path}: {e}"
                )

        await self.db.delete(software)
        await self.db.commit()


    # --Artifacts--

    async def upload_artifact(
        self,
        software_id: int,
        file: UploadFile,
        created_by: str
    ) -> ArtifactOut:
        """
        Привязывает файл (Artifact) к Software Module.
        Сохраняет в s3 или local (в зависимости от указанного типа хранения).
        Создает в БД запись с metadata файла.
        (ВНИМАНИЕ: рекомендуется не смешивать типы хранения при работе,
        может вызвать ошибки.)
        """

        software = await self._get_software_or_404(software_id)

        self._ensure_not_locked(software)

        next_id = await self.artifact_repo.get_next_id()

        storage = StorageFactory.get_storage()

        meta = None

        try:
            meta = await storage.save_file(file, str(next_id))

            artifact = ArtifactORM(
                id=next_id,
                filename=meta["original_filename"],
                size=meta["size"],
                sha256=meta["sha256"],
                storage_kind=settings.STORAGE_KIND,
                storage_path=meta["storage_path"],
                download_url=storage.get_download_url(
                    meta["storage_path"]
                ),
                signature_path=meta.get("signature_path"),
                software_module_id=software_id,
                created_by=created_by
            )

            self.db.add(artifact)

            software.artifacts_count += 1

            await self.software_repo.touch(software_id)

            await self.db.commit()
            await self.db.refresh(artifact)

            return ArtifactOut.model_validate(artifact)

        except Exception as e:
            if meta:
                await storage.delete_file(meta["storage_path"])

            await self.db.rollback()

            raise HTTPException(
                status_code=500,
                detail=f"Upload failed. Error: {e}",
            )


    async def get_artifacts(
        self,
        software_id: int,
    ) -> list[ArtifactOut]:
        """
        Возвращает метаданные всех Artifacts
        отдельного Software Module.
        """

        await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        artifacts = await self.artifact_repo.get_many_by_software_id(
            software_id
        )

        return [
            ArtifactOut.model_validate(artifact)
            for artifact in artifacts
        ]


    async def get_artifact_by_id(
        self,
        software_id: int,
        artifact_id: int,
    ) -> ArtifactOut:
        """
        Возвращает метаданные одного Artifact,
        назначенного на один Software Module.
        """

        # Проверка Software Module
        await self._get_software_or_404(software_id)

        # Проверка Artifact
        artifact = await self._get_artifact_or_404(
            artifact_id,
            software_id,
        )

        return ArtifactOut.model_validate(artifact)


    async def delete_artifact(
        self,
        software_id: int,
        artifact_id: int,
    ) -> None:
        """
        Удаление Artifact
        (включая сам файл и метаданные)
        по его ID и ID Software Module
        """

        # Проверка Software Module
        software = await self._get_software_or_404(software_id)

        self._ensure_not_locked(software)

        # Проверка Artifact
        artifact = await self._get_artifact_or_404(
            artifact_id,
            software_id,
        )

        # Удаление из локального хранилища или S3
        storage = StorageFactory.get_storage()
        await storage.delete_file(artifact.storage_path)

        # Удаляем подпись, если она существует
        if artifact.signature_path:
            await storage.delete_file(artifact.signature_path)

        # Удаление из БД
        await self.db.delete(artifact)

        # Декремент количества артефактов у software module
        software.artifacts_count -= 1

        await self.db.commit()


    # --Software Module Type assignment--

    async def assign_type(
        self,
        software_id: int,
        payload: AssignedSoftwareType,
    ) -> SoftwareModuleOut:
        """Назначает тип (Software Type) на конкретный Software Module."""

        # Проверка наличия устройства и его состояния
        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        if software.type_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot add Software Module: "
                    "Software Module already has a type"
                ),
            )

        # Действие невозможно, если есть активные Action
        exists_flag = (
            await self.action_repo
            .is_active_exists_with_software_module(software_id)
        )

        if exists_flag:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Cannot change type: software module "
                    "is used in active actions"
                ),
            )

        software_type = await self.type_repo.get(
            payload.software_type_id
        )

        if not software_type:
            raise HTTPException(
                status_code=404,
                detail="software Type not found",
            )

        software.type_id = software_type.id

        await self.software_repo.touch(software_id)

        await self.db.commit()
        await self.db.refresh(software)

        return SoftwareModuleOut.model_validate(software)


    async def get_assigned_type(
        self,
        software_id: int,
    ) -> SoftwareTypeOut:
        """
        Возвращает тип (Software Module Type),
        назначенный на конкретный Software Module.
        """

        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        if not software.type_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Software Module does not have assigned "
                    "Software Type"
                ),
            )

        software_type = await self.type_repo.get(software.type_id)

        if not software_type:
            raise HTTPException(
                status_code=404,
                detail="Software Type not found",
            )

        return SoftwareTypeOut.model_validate(software_type)


    async def unassign_type(
        self,
        software_id: int,
    ) -> None:
        """Удаляет назначение Software Type на Software Module."""

        software = await self._get_software_or_404(
            software_id,
            with_artifacts=True,
        )

        if not software.type_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Software Module does not have assigned "
                    "Software Type"
                ),
            )

        software_type = await self.type_repo.get(software.type_id)

        if not software_type:
            raise HTTPException(
                status_code=404,
                detail="Software Type not found",
            )

        software.type_id = None

        await self.software_repo.touch(software_id)

        await self.db.commit()
        await self.db.refresh(software)