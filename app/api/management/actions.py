from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.actions import ActionOut
from app.db.session import get_db

from app.services.action_service import ActionService


router = APIRouter(tags=['Actions'], prefix='/actions')


def get_service(db: AsyncSession = Depends(get_db)) -> ActionService:
    return ActionService(db)


@router.get(
    "",
    response_model=list[ActionOut],
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "List of Actions"},
    },
)
async def get_actions(service: ActionService = Depends(get_service)) -> list[ActionOut]:
    """Возвращает список существующих Actions"""
    return await service.get_all()


@router.get(
    "/{action_id}",
    response_model=ActionOut,
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Action found"},
        404: {"description": "Action not found"},
        422: {"description": "Validation error"},
    },
)
async def get_action_by_id(action_id: int, service: ActionService = Depends(get_service)) -> ActionOut:
    """Возвращает Action по его ID"""
    return await service.get_by_id(action_id)
