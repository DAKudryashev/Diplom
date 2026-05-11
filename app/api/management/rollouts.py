from fastapi import APIRouter, Depends, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.rollouts import RolloutCreate, RolloutUpdate, RolloutCreated, RolloutOut, RolloutGroupOut
from app.schemas.targets import TargetCreated

from app.tasks.rollout_tasks import prepare_rollout_groups, start_group, enqueue_next_group_by_group_id

from app.services.rollout_service import RolloutService


router = APIRouter(prefix="/rollouts", tags=["Rollouts"])


def get_service(db: AsyncSession = Depends(get_db)):
    return RolloutService(db)


@router.post("", response_model=RolloutCreated, status_code=status.HTTP_201_CREATED)
async def create_rollout(
    payload: RolloutCreate,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service)
) -> RolloutCreated:

    rollout = await service.create(payload)

    # Запускаем фоновую задачу на подготовку групп
    background_tasks.add_task(prepare_rollout_groups, rollout.id)

    return RolloutCreated.model_validate(rollout)


@router.put("/{rollout_id}", response_model=RolloutCreated)
async def update_rollout(
    rollout_id: int,
    payload: RolloutUpdate,
    service: RolloutService = Depends(get_service)
) -> RolloutCreated:
    return await service.update(rollout_id, payload)


@router.get("", response_model=list[RolloutOut])
async def get_rollouts(service: RolloutService = Depends(get_service)) -> list[RolloutOut]:
    return await service.get_all()


@router.get("/{rollout_id}", response_model=RolloutOut)
async def get_rollout(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    return await service.get_one(rollout_id)


@router.delete("/{rollout_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rollout(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
):
    await service.delete(rollout_id)


@router.post("/{rollout_id}/start", response_model=RolloutOut)
async def start_rollout(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    rollout, first_group_id = await service.start(rollout_id)
    background_tasks.add_task(start_group, first_group_id)

    return RolloutOut.model_validate(rollout)


@router.post("/{rollout_id}/pause", response_model=RolloutOut)
async def pause_rollout(rollout_id: int, service: RolloutService = Depends(get_service)) -> RolloutOut:
    return await service.pause(rollout_id)


@router.post("/{rollout_id}/resume", response_model=RolloutOut)
async def resume_rollout(
        rollout_id: int,
        background_tasks: BackgroundTasks,
        service: RolloutService = Depends(get_service)
) -> RolloutOut:
    rollout, groups = await service.resume(rollout_id)

    # После возобновления проверяем все незавершённые группы, чтобы при необходимости запустить следующую
    for group in groups:
        background_tasks.add_task(enqueue_next_group_by_group_id, group.id)

    return RolloutOut.model_validate(rollout)


@router.post("/{rollout_id}/trigger_next_group", response_model=RolloutOut)
async def trigger_next_group(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    rollout, next_group_id = await service.trigger_next_group(rollout_id)

    background_tasks.add_task(start_group, next_group_id)

    return RolloutOut.model_validate(rollout)


@router.get("/{rollout_id}/rollout_groups", response_model=list[RolloutGroupOut])
async def get_rollout_groups_by_rollout_id(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
) -> list[RolloutGroupOut]:
    return await service.get_groups(rollout_id)


@router.get("/{rollout_id}/rollout_groups/{group_id}/targets", response_model=list[TargetCreated])
async def get_targets_form_rollout_group(
    rollout_id: int,
    group_id: int,
    service: RolloutService = Depends(get_service)
) -> list[TargetCreated]:
    """Возвращает список устройств, назначенных в конкретную группу."""
    return await service.get_targets(rollout_id, group_id)
