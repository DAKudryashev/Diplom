from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.actions import ActionOut
from app.db.session import get_db
from app.models.action import ActionORM


router = APIRouter(tags=['Actions'], prefix='/rest/v1/actions')


@router.get('', response_model=list[ActionOut])
async def get_actions(db: AsyncSession = Depends(get_db)) -> list[ActionOut]:
    """Возвращает список существующих Actions"""
    res = await db.execute(select(ActionORM).order_by(ActionORM.created_at.desc()))
    return [ActionOut.model_validate(action) for action in res.scalars().all()]


@router.get('/{action_id}', response_model=ActionOut)
async def get_action_by_id(action_id: int, db: AsyncSession = Depends(get_db)) -> ActionOut:
    """Возвращает список существующих Actions"""
    res = await db.execute(select(ActionORM).where(ActionORM.id==action_id))
    action = res.scalar_one_or_none()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found")
    return ActionOut.model_validate(action)
