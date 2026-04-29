from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update, exists
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.software_module import SoftwareModuleORM


class SoftwareRepository:
    """Repository для работы с SoftwareModuleORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, software_id: int) -> SoftwareModuleORM | None:
        """
        Получение без связей
        """
        software = await self.db.get(SoftwareModuleORM, software_id)
        return software


    async def get_all_with_artifacts(self) -> list[SoftwareModuleORM]:
        """SMs + Artifacts"""

        stmt = (
            select(SoftwareModuleORM)
            .order_by(
                SoftwareModuleORM.created_at.desc()
            )
            .options(
                selectinload(SoftwareModuleORM.artifacts)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_with_artifacts(self, software_id: int) -> SoftwareModuleORM | None:
        """SM + Artifacts"""

        stmt = (
            select(SoftwareModuleORM)
            .where(
                SoftwareModuleORM.id == software_id
            )
            .options(
                selectinload(SoftwareModuleORM.artifacts)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_with_distributions(self, software_id: int) -> SoftwareModuleORM | None:
        """SM + Distribution Sets"""

        stmt = (
            select(SoftwareModuleORM)
            .where(
                SoftwareModuleORM.id == software_id
            )
            .options(
                selectinload(SoftwareModuleORM.distribution_sets)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def is_exists_with_such_type(self, sm_type_id: int) -> bool:

        stmt = (
            exists(SoftwareModuleORM)
            .where(
                SoftwareModuleORM.type_id == sm_type_id
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def touch(self, software_id: int):
        await self.db.execute(
            update(SoftwareModuleORM)
            .where(SoftwareModuleORM.id == software_id)
            .values(updated_at=datetime.now(timezone.utc))
        )