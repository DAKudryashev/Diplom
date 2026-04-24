import uuid
from datetime import datetime, timezone

from sqlalchemy import update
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