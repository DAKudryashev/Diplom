from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.artifact import ArtifactORM


class ArtifactRepository:
    """Repository для работы с ArtifactORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get_with_software_module(
        self,
        artifact_id: int,
    ) -> ArtifactORM | None:

        stmt = (
            select(ArtifactORM)
            .where(ArtifactORM.id == artifact_id)
            .options(
                selectinload(ArtifactORM.software_module)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_by_id_and_software_id(
        self,
        artifact_id: int,
        software_id:int
    ) -> ArtifactORM | None:

        stmt = (
            select(ArtifactORM)
            .where(
                ArtifactORM.id == artifact_id,
                ArtifactORM.software_module_id == software_id
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()