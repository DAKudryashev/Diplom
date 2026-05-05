from datetime import datetime, timezone
from sqlalchemy import update
from app.db.session import SessionLocal
from app.models.action import ActionORM, ActionStatus, ActionType


async def enforce_forcetime_job():
    async with SessionLocal() as db:
        now = datetime.now(timezone.utc)
        stmt = (
            update(ActionORM)
            .where(
                ActionORM.forcetime <= now,
                ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.WAITING_FOR_CONFIRMATION]),
                ActionORM.type == ActionType.SOFT
            )
            .values(type=ActionType.FORCED)
        )
        result = await db.execute(stmt)
        await db.commit()
        if result.rowcount:
            print(f"[Job] Forced {result.rowcount} actions due to forcetime")