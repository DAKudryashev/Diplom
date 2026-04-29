from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, update, exists

from app.models.target_type import TargetTypeORM


class TargetTypeRepository:
    """Repository для работы с TargetTypeORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, t_type_id: int) -> TargetTypeORM | None:
        """
        Получение без связей
        """
        result = await self.db.get(TargetTypeORM, t_type_id)
        return result


    async def get_all(self) -> list[TargetTypeORM]:

        stmt = (
            select(TargetTypeORM)
            .order_by(
                TargetTypeORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_with_compatible_ds_types(self, t_type_id: int) -> TargetTypeORM | None:
        """Target Type + Compatible Distribution Set Types"""

        stmt = (
            select(TargetTypeORM)
            .where(
                TargetTypeORM.id == t_type_id
            )
            .options(
                selectinload(TargetTypeORM.compatible_distribution_types)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def is_name_duplicate_exists(self, t_type_name: str) -> bool:

        stmt = (
            exists(TargetTypeORM)
            .where(
                TargetTypeORM.name == t_type_name
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def touch(self, t_type_id):
        await self.db.execute(
            update(TargetTypeORM)
            .where(TargetTypeORM.id == t_type_id)
            .values(updated_at=datetime.now(timezone.utc))
        )