from fastapi import APIRouter, Depends, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.rollouts import RolloutCreate, RolloutUpdate, RolloutCreated, RolloutOut, RolloutGroupOut
from app.schemas.targets import TargetCreated

from app.tasks.rollout_tasks import prepare_rollout_groups, start_group, enqueue_next_group_by_group_id

from app.services.rollout_service import RolloutService

from app.models.user import UserORM
from app.core.security import require_role, RequireWrite, RequireRead

from app.api.responses import CONFLICT, NOT_FOUND, OK, CREATED, VALIDATION_ERROR, NO_CONTENT, UNAUTHORIZED, FORBIDDEN


router = APIRouter(prefix="/rollouts", tags=["Rollouts"])


def get_service(db: AsyncSession = Depends(get_db)):
    return RolloutService(db)


@router.post(
    "",
    response_model=RolloutCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **VALIDATION_ERROR,
        **CONFLICT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_rollout(
    payload: RolloutCreate,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> RolloutCreated:
    """
    Создает Rollout в соответствии с задаваемыми параметрами. Подготовка групп происходит в
    фоновой задаче после ответа.
    """
    rollout = await service.create(payload, created_by=current_user.username)

    # Запускаем фоновую задачу на подготовку групп
    background_tasks.add_task(prepare_rollout_groups, rollout.id)

    return RolloutCreated.model_validate(rollout)


@router.put(
    "/{rollout_id}",
    response_model=RolloutCreated,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **VALIDATION_ERROR,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def update_rollout(
    rollout_id: int,
    payload: RolloutUpdate,
    service: RolloutService = Depends(get_service)
) -> RolloutCreated:
    """Обновляет некоторые поле Rollout."""
    return await service.update(rollout_id, payload)


@router.get(
    "",
    response_model=list[RolloutOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_rollouts(service: RolloutService = Depends(get_service)) -> list[RolloutOut]:
    """Возвращает список всех Rollout."""
    return await service.get_all()


@router.get(
    "/{rollout_id}",
    response_model=RolloutOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_rollout(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    """Возвращает конкретный Rollout по его ID."""
    return await service.get_one(rollout_id)


@router.delete(
    "/{rollout_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_rollout(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
):
    """Удаляет Rollout по его ID."""
    await service.delete(rollout_id)


@router.post(
    "/{rollout_id}/start",
    response_model=RolloutOut,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **CONFLICT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def start_rollout(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    """
    Возвращает Rollout с обновленными полями.
    Запускает фоновую задачу на запуск первой группы. При этом отменяются все активные действия
    на затронутых устройствах и создаются новые.
    """
    rollout, first_group_id = await service.start(rollout_id)
    background_tasks.add_task(start_group, first_group_id)

    return RolloutOut.model_validate(rollout)


@router.post(
    "/{rollout_id}/pause",
    response_model=RolloutOut,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def pause_rollout(rollout_id: int, service: RolloutService = Depends(get_service)) -> RolloutOut:
    """
    Временно приостанавливает Rollout. (Устройства с уже созданными действиями могут обновляться,
    но прогресса не будет до отмены паузы).
    """
    return await service.pause(rollout_id)


@router.post(
    "/{rollout_id}/resume",
    response_model=RolloutOut,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def resume_rollout(
        rollout_id: int,
        background_tasks: BackgroundTasks,
        service: RolloutService = Depends(get_service)
) -> RolloutOut:
    """
    Возобновляет приостановленный Rollout. При этом, запускается фоновая задача
    на проверку пропущенных в процессе приостановки событий.
    """
    rollout, groups = await service.resume(rollout_id)

    # После возобновления проверяем все незавершённые группы, чтобы при необходимости запустить следующую
    for group in groups:
        background_tasks.add_task(enqueue_next_group_by_group_id, group.id)

    return RolloutOut.model_validate(rollout)


@router.post(
    "/{rollout_id}/trigger_next_group",
    response_model=RolloutOut,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def trigger_next_group(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    service: RolloutService = Depends(get_service)
) -> RolloutOut:
    """
    Позволяет запустить следующую группу вручную. Может быть полезно, если Rollout
    был остановлен из-за ошибок, но его необходимо продолжить или при необходимости
    перейти к управлению двумя параллельными потоками обновлений.
    Запуск группы происходит в фоне.
    """
    rollout, next_group_id = await service.trigger_next_group(rollout_id)

    background_tasks.add_task(start_group, next_group_id)

    return RolloutOut.model_validate(rollout)


@router.get(
    "/{rollout_id}/rollout_groups",
    response_model=list[RolloutGroupOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_rollout_groups_by_rollout_id(
    rollout_id: int,
    service: RolloutService = Depends(get_service)
) -> list[RolloutGroupOut]:
    """
    Возвращает список групп устройств, принадлежащих конкретному Rollout.
    """
    return await service.get_groups(rollout_id)


@router.get(
    "/{rollout_id}/rollout_groups/{group_id}/targets",
    response_model=list[TargetCreated],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_targets_form_rollout_group(
    rollout_id: int,
    group_id: int,
    service: RolloutService = Depends(get_service)
) -> list[TargetCreated]:
    """Возвращает список устройств, затронутых конкретной группой Rollout."""
    return await service.get_targets(rollout_id, group_id)
