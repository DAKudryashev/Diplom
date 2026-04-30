import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update, exists, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target import TargetORM
from app.models.target_metadata import TargetMetadataORM


class TargetRepository:
    """Repository для работы с TargetORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get_by_controller_id(self, controller_id: str) -> TargetORM | None:

        stmt = (
            select(TargetORM)
            .where(
                and_(
                    TargetORM.controller_id == controller_id,
                    TargetORM.deleted == False
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def is_controller_id_duplicated(self, controller_id: str) -> bool:

        stmt = (
            exists(TargetORM)
            .where(
                TargetORM.controller_id == controller_id
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def get_all_undeleted(self) -> list[TargetORM]:

        stmt = (
            select(TargetORM)
            .where(
                TargetORM.deleted == False
            )
            .order_by(
                TargetORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def touch(self, controller_id: str):
        await self.db.execute(
            update(TargetORM)
            .where(TargetORM.controller_id == controller_id)
            .values(
                updated_at=datetime.now(timezone.utc)
            )
        )


    async def touch_last_query(
        self,
        target_id: uuid.UUID,
    ) -> None:

        await self.db.execute(
            update(TargetORM)
            .where(TargetORM.id == target_id)
            .values(
                last_target_query_date=datetime.now(timezone.utc)
            )
        )


    async def get_first_by_assigned_ds(
            self,
            assigned_ds_id: int
    ) -> TargetORM | None:

        stmt = (
            select(TargetORM)
            .where(
                TargetORM.assigned_distribution_set_id == assigned_ds_id
            )
        )

        result = await self.db.execute(stmt)
        return result.first()


    async def is_exists_with_such_type(self, t_type_id: int) -> bool:

        stmt = (
            exists(TargetORM)
            .where(
                and_(
                    TargetORM.target_type_id == t_type_id,
                    TargetORM.deleted == False
                )
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def is_exists_with_such_type_with_assigned_ds(
        self,
        t_type_id: int
    ) -> bool:

        stmt = (
            exists(TargetORM)
            .where(
                and_(
                    TargetORM.target_type_id == t_type_id,
                    TargetORM.deleted == False,
                    TargetORM.assigned_distribution_set_id.isnot(None)
                )
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def get_all_metadata_by_controller_id(
        self,
        controller_id: str
    ) -> list[TargetMetadataORM]:

        stmt = (
            select(TargetMetadataORM)
            .where(
                TargetMetadataORM.target_controller_id == controller_id
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_metadata_by_key_and_controller_id(
        self,
        controller_id: str,
        metadata_key: str
    ) -> TargetMetadataORM | None:

        stmt = (
            select(TargetMetadataORM)
            .where(
                TargetMetadataORM.target_controller_id == controller_id,
                TargetMetadataORM.key == metadata_key
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_duplicates_in_metadata_keys(
        self,
        controller_id: str,
        keys: list[str]
    ) -> list[str]:

        stmt = (
            select(TargetMetadataORM.key)
            .where(
            TargetMetadataORM.target_controller_id == controller_id,
            TargetMetadataORM.key.in_(keys)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()
