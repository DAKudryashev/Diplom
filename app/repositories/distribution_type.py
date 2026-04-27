from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution_type import DistributionTypeORM


class DistributionTypeRepository:
    """Repository для работы с DistributionTypeORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, ds_type_id: int) -> DistributionTypeORM | None:
        """
        Получение без связей
        """
        ds_type = await self.db.get(DistributionTypeORM, ds_type_id)
        return ds_type