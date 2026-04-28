from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update

from app.models.software_type import SoftwareTypeORM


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

