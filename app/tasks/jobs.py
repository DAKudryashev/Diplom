from datetime import datetime, timezone
from sqlalchemy import update, delete

from app.db.session import SessionLocal
from app.models.action import ActionORM, ActionStatus, ActionType
from app.models.user_refresh_token import UserRefreshTokenORM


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


async def cleanup_expired_refresh_tokens():
    async with SessionLocal() as db:
        stmt = delete(UserRefreshTokenORM).where(UserRefreshTokenORM.expires_at <= datetime.now(timezone.utc))
        result = await db.execute(stmt)
        await db.commit()
        if result.rowcount:
            print(f"Cleaned up {result.rowcount} expired refresh tokens")