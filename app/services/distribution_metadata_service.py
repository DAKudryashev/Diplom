from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution_metadata import DistributionSetMetadataORM

from app.repositories.distribution_set import DistributionSetRepository
from app.schemas.distribution_sets import (
    DistributionMetadataCreate,
    DistributionMetadataUpdate,
    DistributionMetadataOut,
)


class DistributionMetadataService:
    """
    Сервис работы с Distribution Set Metadata.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.distribution_repo = DistributionSetRepository(db)


    # CRUD

    async def create_many(
        self,
        distribution_id: int,
        payload: list[DistributionMetadataCreate],
    ) -> list[DistributionMetadataOut]:
        """
        Создание набора metadata ключей для Distribution Set.
        """

        distribution = await self.distribution_repo.get(distribution_id)

        if not distribution:
            raise HTTPException(404, "Distribution not found")

        # Проверка дубликатов в request
        keys = [m.key for m in payload]
        if len(keys) != len(set(keys)):
            raise HTTPException(400, "Duplicate keys in request")

        # Проверка существующих ключей в БД
        existing_keys = await self.distribution_repo.get_duplicates_in_metadata_keys(
            distribution_id,
            keys,
        )

        if existing_keys:
            raise HTTPException(
                409,
                f"Metadata keys already exist: {', '.join(existing_keys)}",
            )

        objects = [
            DistributionSetMetadataORM(
                distribution_id=distribution_id,
                key=m.key,
                value=m.value,
            )
            for m in payload
        ]

        await self.distribution_repo.touch(distribution_id)

        self.db.add_all(objects)
        await self.db.commit()

        for obj in objects:
            await self.db.refresh(obj)

        return [DistributionMetadataOut.model_validate(obj) for obj in objects]


    async def get_all(
        self,
        distribution_id: int,
    ) -> list[DistributionMetadataOut]:
        """
        Получение всех metadata для Distribution Set.
        """

        distribution = await self.distribution_repo.get(distribution_id)

        if not distribution:
            raise HTTPException(404, "Distribution not found")

        metadata = await self.distribution_repo.get_metadata_by_ds_id(
            distribution_id
        )

        return [DistributionMetadataOut.model_validate(m) for m in metadata]


    async def get_one(
        self,
        distribution_id: int,
        key: str,
    ) -> DistributionMetadataOut:
        """
        Получение metadata по ключу.
        """

        distribution = await self.distribution_repo.get(distribution_id)

        if not distribution:
            raise HTTPException(404, "Distribution not found")

        metadata = await self.distribution_repo.get_metadata_by_key_and_ds_id(
            distribution_id,
            key,
        )

        if not metadata:
            raise HTTPException(404, "Metadata not found")

        return DistributionMetadataOut.model_validate(metadata)


    async def update(
        self,
        distribution_id: int,
        key: str,
        payload: DistributionMetadataUpdate,
    ) -> DistributionMetadataOut:
        """
        Обновление metadata значения.
        """

        distribution = await self.distribution_repo.get(distribution_id)

        if not distribution:
            raise HTTPException(404, "Distribution not found")

        metadata = await self.distribution_repo.get_metadata_by_key_and_ds_id(
            distribution_id,
            key,
        )

        if not metadata:
            raise HTTPException(404, "Metadata not found")

        metadata.value = payload.value

        await self.distribution_repo.touch(distribution_id)

        await self.db.commit()
        await self.db.refresh(metadata)

        return DistributionMetadataOut.model_validate(metadata)


    async def delete(
        self,
        distribution_id: int,
        key: str,
    ) -> None:
        """
        Удаление metadata по ключу.
        """

        distribution = await self.distribution_repo.get(distribution_id)

        if not distribution:
            raise HTTPException(404, "Distribution not found")

        metadata = await self.distribution_repo.get_metadata_by_key_and_ds_id(
            distribution_id,
            key,
        )

        if not metadata:
            raise HTTPException(404, "Metadata not found")

        await self.distribution_repo.touch(distribution_id)

        await self.db.delete(metadata)
        await self.db.commit()