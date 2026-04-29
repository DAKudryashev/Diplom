import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update, exists, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target import TargetORM


class TargetRepository:
    """Repository для работы с TargetORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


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

