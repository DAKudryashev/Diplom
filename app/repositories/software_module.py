from __future__ import annotations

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