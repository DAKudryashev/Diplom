from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target_metadata import TargetMetadataORM

from app.schemas.targets import (
    TargetMetadataCreate,
    TargetMetadataUpdate,
    TargetMetadataOut
)

from app.repositories.target import TargetRepository


class TargetMetadataService:
    """Бизнес-логика вокруг TargetMetadataORM"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.target_repo = TargetRepository(db)


    # --Helpers--

    async def _get_target_or_404(self, controller_id: str):
        target = await self.target_repo.get_by_controller_id(controller_id)
        if not target:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target not found"
            )
        return target


    async def _get_metadata_or_404(
        self,
        controller_id: str,
        metadata_key: str
    ):
        metadata = await self.target_repo.get_metadata_by_key_and_controller_id(
            controller_id,
            metadata_key
        )

        if not metadata:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Metadata not found"
            )

        return metadata


    # --CRUD--

    async def create_list_of_target_metadata(
        self,
        controller_id: str,
        payload: list[TargetMetadataCreate]
    ) -> list[TargetMetadataOut]:
        """
        Создает метаданные для конкретного Target.
        """
        await self._get_target_or_404(controller_id)

        # Проверка дубликатов ключей в запросе
        keys_in_payload = [m.key for m in payload]
        if len(keys_in_payload) != len(set(keys_in_payload)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Duplicate keys in request"
            )

        # Проверка существующих ключей в БД для этого Target
        existing_keys = set(
            await self.target_repo.get_duplicates_in_metadata_keys(
                controller_id,
                keys_in_payload
            )
        )

        if existing_keys:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Metadata keys already exist: {', '.join(existing_keys)}"
            )

        new_metadata = [
            TargetMetadataORM(
                target_controller_id=controller_id,
                key=meta.key,
                value=meta.value
            )
            for meta in payload
        ]

        self.db.add_all(new_metadata)
        await self.db.commit()

        for meta in new_metadata:
            await self.db.refresh(meta)

        return [TargetMetadataOut.model_validate(meta) for meta in new_metadata]


    async def get_targets_metadata(
        self,
        controller_id: str
    ) -> list[TargetMetadataOut]:
        """
        Возвращает все метаданные, привязанные к конкретному Target.
        """
        target = await self._get_target_or_404(controller_id)

        metadata = await self.target_repo.get_all_metadata_by_controller_id(
            target.controller_id
        )

        return [TargetMetadataOut.model_validate(meta) for meta in metadata]


    async def update_metadata(
        self,
        controller_id: str,
        metadata_key: str,
        payload: TargetMetadataUpdate
    ) -> TargetMetadataOut:
        """
        Обновляет значение metadata конкретного Target по key.
        """
        await self._get_target_or_404(controller_id)

        metadata = await self._get_metadata_or_404(
            controller_id,
            metadata_key
        )

        metadata.value = payload.value

        await self.db.commit()
        await self.db.refresh(metadata)

        return TargetMetadataOut.model_validate(metadata)


    async def get_single_metadata(
        self,
        controller_id: str,
        metadata_key: str
    ) -> TargetMetadataOut:
        """
        Возвращает metadata c Target по key.
        """
        await self._get_target_or_404(controller_id)

        metadata = await self._get_metadata_or_404(
            controller_id,
            metadata_key
        )

        return TargetMetadataOut.model_validate(metadata)


    async def delete_targets_metadata(
        self,
        controller_id: str,
        metadata_key: str
    ):
        """
        Удаляет metadata с конкретного Target по key.
        """
        await self._get_target_or_404(controller_id)

        metadata = await self._get_metadata_or_404(
            controller_id,
            metadata_key
        )

        await self.db.delete(metadata)
        await self.db.commit()