from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.distribution_set import DistributionSetORM


class DistributionSetRepository:
    """Repository для работы с DistributionSetORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get_with_software_modules(
        self,
        ds_id: int,
    ) -> DistributionSetORM | None:

        stmt = (
            select(DistributionSetORM)
            .where(DistributionSetORM.id == ds_id)
            .options(
                selectinload(
                    DistributionSetORM.software_modules
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()