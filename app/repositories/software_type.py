from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, exists

from app.models.software_type import SoftwareTypeORM
from app.models.software_module import SoftwareModuleORM


class SoftwareTypeRepository:
    """Repository для работы с SoftwareTypeORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, sm_type_id: int) -> SoftwareTypeORM | None:
        """
        Получение без связей
        """
        result = await self.db.get(SoftwareTypeORM, sm_type_id)
        return result


    async def get_all(self) -> list[SoftwareTypeORM]:

        stmt = (
            select(SoftwareTypeORM)
            .order_by(
                SoftwareTypeORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_many_by_ids(
        self,
        sm_type_ids : list[int]
    ) -> list[SoftwareTypeORM]:

        stmt = (
            select(SoftwareTypeORM)
            .where(
                SoftwareTypeORM.id.in_(sm_type_ids)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def is_name_duplicate_exists(self, sm_type_name: str) -> bool:

        stmt = (
            exists(SoftwareTypeORM)
            .where(
                SoftwareTypeORM.name == sm_type_name
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def touch(self, sm_type_id: int):
        await self.db.execute(
            update(SoftwareTypeORM)
            .where(SoftwareTypeORM.id == sm_type_id)
            .values(updated_at=datetime.now(timezone.utc))
        )

