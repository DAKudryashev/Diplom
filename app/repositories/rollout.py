from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, exists, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rollout import RolloutORM
from app.models.rollout_group import RolloutGroupORM, RolloutGroupStatus


class RolloutRepository:
    """Repository для работы с RolloutORM и RolloutGroupORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, rollout_id: int) -> RolloutORM | None:
        return await self.db.get(RolloutORM, rollout_id)


    async def get_with_groups(self, rollout_id: int) -> RolloutORM | None:
        stmt = (
            select(RolloutORM)
            .where(
                RolloutORM.id == rollout_id
            )
            .options(
                selectinload(RolloutORM.groups)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_all_with_groups(self) -> list[RolloutORM]:

        stmt = (
            select(RolloutORM)
            .options(
                selectinload(RolloutORM.groups)
            )
            .order_by(
                RolloutORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def is_rollout_name_exists(self, rollout_name: str) -> bool:

        stmt = (
            exists(RolloutORM)
            .where(RolloutORM.name == rollout_name)
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def get_active_groups(self, rollout_id: int) -> list[RolloutGroupORM]:

        stmt = (
            select(RolloutGroupORM)
            .where(
                RolloutGroupORM.rollout_id == rollout_id,
                RolloutGroupORM.status.in_(
                    [RolloutGroupStatus.READY,
                     RolloutGroupStatus.RUNNING]
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_all_groups(self, rollout_id: int) -> list[RolloutGroupORM]:

        stmt = (
            select(RolloutGroupORM)
            .where(
                RolloutGroupORM.rollout_id == rollout_id
            )
            .order_by(
                RolloutGroupORM.name
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_group_with_targets(self, rollout_id: int, group_id: int) -> RolloutGroupORM:

        stmt = (
            select(RolloutGroupORM)
            .where(
                RolloutGroupORM.rollout_id == rollout_id,
                RolloutGroupORM.id == group_id
            )
            .options(
                selectinload(RolloutGroupORM.targets)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()