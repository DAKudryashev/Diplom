from datetime import datetime, timezone
from sqlalchemy import select, and_, update, exists
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution_set import DistributionSetORM
from app.models.distribution_metadata import DistributionSetMetadataORM
from app.models.software_module import SoftwareModuleORM
from app.models.distribution_type import DistributionTypeORM
from app.models.distribution_type_software_type import distribution_type_software_type


class DistributionSetRepository:
    """
    Repository для работы с DistributionSetORM, DistributionSetMetadataORM
    """

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, ds_id: int) -> DistributionSetORM | None:

        stmt = (
            select(DistributionSetORM)
            .where(
                DistributionSetORM.id == ds_id,
                DistributionSetORM.deleted == False
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_with_software_modules(
        self,
        ds_id: int,
    ) -> DistributionSetORM | None:

        stmt = (
            select(DistributionSetORM)
            .where(
                DistributionSetORM.id == ds_id,
                DistributionSetORM.deleted == False
            )
            .options(
                selectinload(
                    DistributionSetORM.software_modules
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_with_software_modules_and_type(self, ds_id: int) -> DistributionSetORM | None:
        """DS + DS Type + Software Modules"""

        stmt = (
            select(DistributionSetORM)
            .where(
                DistributionSetORM.id == ds_id,
                DistributionSetORM.deleted == False
            )
            .options(
                selectinload(DistributionSetORM.software_modules),
                selectinload(DistributionSetORM.distribution_type)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_all_with_software_modules(self) -> list[DistributionSetORM]:

        stmt = (
            select(DistributionSetORM)
            .where(DistributionSetORM.deleted==False)
            .order_by(
                DistributionSetORM.created_at.desc()
            )
            .options(
                selectinload(
                    DistributionSetORM.software_modules
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_full(self, ds_id: int) -> DistributionSetORM | None:
        """
        DS + DS Type (со связанными Software Type) + Software Modules + Software Type.
        Для проверки корректной комплектации DS.
        """

        stmt = (
            select(DistributionSetORM)
            .where(
                DistributionSetORM.id == ds_id,
                DistributionSetORM.deleted == False
            )
            .options(
                selectinload(DistributionSetORM.software_modules)
                .selectinload(SoftwareModuleORM.type),

                selectinload(DistributionSetORM.distribution_type)
                .selectinload(DistributionTypeORM.software_types)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def is_exists_by_type_id(
        self,
        ds_type_id: int,
    ) -> bool:
        """Проверка существования DS с данным типом"""

        stmt = (
            exists(DistributionSetORM)
            .where(
                DistributionSetORM.distribution_type_id == ds_type_id,
                DistributionSetORM.deleted == False
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def is_exists_locked_by_type_id(
        self,
        ds_type_id: int,
    ) -> bool:
        """Проверка существования locked DS с данным типом"""
        stmt = (
            exists(DistributionSetORM)
            .where(
                DistributionSetORM.distribution_type_id == ds_type_id,
                DistributionSetORM.deleted == False,
                DistributionSetORM.locked == True
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def check_software_compatibility(
        self,
        distribution: DistributionSetORM,
        software: SoftwareModuleORM,
    ) -> bool:
        """
        Проверка совместимости Software Module с Distribution Set.
        """

        # Если у Distribution Set нет типа — совместимость всегда true
        if distribution.distribution_type_id is None:
            return True

        # Если у DS есть тип, но у software нет типа — запрещено
        if software.type_id is None:
            return False

        stmt = (
            select(distribution_type_software_type)
            .where(
                and_(
                    distribution_type_software_type.c.distribution_set_type_id
                    == distribution.distribution_type_id,
                    distribution_type_software_type.c.software_module_type_id
                    == software.type_id,
                )
            )
            .limit(1)
        )

        result = await self.db.execute(stmt)

        return result.first() is not None


    async def touch(self, distribution_id: int):
        await self.db.execute(
            update(DistributionSetORM)
            .where(DistributionSetORM.id == distribution_id)
            .values(updated_at=datetime.now(timezone.utc))
        )


    # --Distribution Metadata--

    async def get_metadata_by_ds_id(
            self,
            ds_id: int
    ) -> list[DistributionSetMetadataORM]:
        """
        Получение дочерней сущности Metadata списком
        """

        stmt = (
            select(DistributionSetMetadataORM)
            .where(
                DistributionSetMetadataORM.distribution_id == ds_id
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_metadata_by_key_and_ds_id(
            self,
            ds_id: int,
            metadata_key: str
    ) -> DistributionSetMetadataORM | None:
        """
        Получение дочерней сущности Metadata по ее ключу и ds_id
        """

        stmt = (
            select(DistributionSetMetadataORM)
            .where(
                DistributionSetMetadataORM.distribution_id == ds_id,
                DistributionSetMetadataORM.key == metadata_key
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_duplicates_in_metadata_keys(
            self,
            ds_id,
            keys
    ) -> list[str]:
        """
        Получение списка дубликатов ключей сущности Metadata с предоставленным массивом
        """

        stmt = (
            select(DistributionSetMetadataORM.key)
            .where(
                DistributionSetMetadataORM.distribution_id == ds_id,
                DistributionSetMetadataORM.key.in_(keys)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()