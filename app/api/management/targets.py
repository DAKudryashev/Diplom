from fastapi import APIRouter, status, Depends, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.targets import (
    TargetCreate, TargetCreated, AutoconfirmStatus, TargetAutoconfirm,
    AssignedDSPut, TargetUpdate, AssignedTType,
    TargetMetadataCreate, TargetMetadataUpdate, TargetMetadataOut
)
from app.schemas.target_types import TargetTypeOut
from app.schemas.distribution_sets import DistributionSetOut
from app.schemas.actions import ActionOut, ActionStatusOut

from app.db.session import get_db

from app.services.target_service import TargetService
from app.services.target_metadata_service import TargetMetadataService

from app.tasks.rollout_tasks import enqueue_next_group_by_group_id

from app.models.user import UserORM
from app.core.security import require_role, RequireWrite, RequireRead

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, CONFLICT, NO_CONTENT, UNAUTHORIZED, FORBIDDEN


router = APIRouter(tags=['Targets'], prefix='/targets')


def get_service(db: AsyncSession = Depends(get_db)) -> TargetService:
    return TargetService(db)


def get_metadata_service(db: AsyncSession = Depends(get_db)) -> TargetMetadataService:
    return TargetMetadataService(db)


# --CRUD--

@router.post(
    '',
    response_model=TargetCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_409_CONFLICT: {"description": "controller_id already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_target(
    payload: TargetCreate,
    service: TargetService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> TargetCreated:
    """Создает целевое устройство (Target)."""
    return await service.create_target(payload, created_by=current_user.username)


@router.put(
    '/{controller_id}',
    response_model=TargetCreated,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Target with such controller_id already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def update_target(controller_id: str,
                        payload: TargetUpdate,
                        service: TargetService = Depends(get_service)
                        ) -> TargetCreated:
    """Обновляет параметры Target."""
    return await service.update_target(controller_id, payload)


@router.get(
    '',
    response_model=list[TargetCreated],
    dependencies=[RequireRead],
    responses={
        **OK,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_targets(service: TargetService = Depends(get_service)) -> list[TargetCreated]:
    """
    Возвращает список всех целевых устройств в порядке создания
    (исключая мягко удаленные).
    """
    return await service.get_targets()


@router.get(
    '/{controller_id}',
    response_model=TargetCreated,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_target_by_id(controller_id: str, service: TargetService = Depends(get_service)) -> TargetCreated:
    """Возвращает девайс по controller_ID."""
    return await service.get_target_by_id(controller_id)


@router.delete(
    '/{controller_id}',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_target(
        background_tasks: BackgroundTasks,
        controller_id: str,
        soft: bool = False,
        service: TargetService = Depends(get_service)
):
    """
    Удаляет девайс по controller_ID (soft=true - оставит запись в БД, Actions отменяются;
    soft=false|null - полностью удалит устройство со всеми связанными Actions).
    """
    group_ids = await service.delete_target(controller_id, soft)

    for gid in group_ids:
        background_tasks.add_task(enqueue_next_group_by_group_id, gid)


# --Target Types--

@router.put(
    '/{controller_id}/target_type',
    response_model=TargetCreated,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def assign_target_type(controller_id: str,
                             payload: AssignedTType,
                             service: TargetService = Depends(get_service)
                             ) -> TargetCreated:
    """Назначает тип устройства (Target Type) на конкретное устройство (Target)."""
    return await service.assign_target_type(controller_id, payload)


@router.get(
    '/{controller_id}/target_type',
    response_model=TargetTypeOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Target does not have assigned Target Type"},
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_assigned_target_type(controller_id: str, service: TargetService = Depends(get_service)) -> TargetTypeOut:
    """Возвращает назначенный на конкретное устройство Target Type."""
    return await service.get_assigned_target_type(controller_id)


@router.delete(
    '/{controller_id}/target_type',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def unassign_target_type(controller_id: str, service: TargetService = Depends(get_service)):
    """Удаляет назначение Target Type на устройство (Target)."""
    await service.unassign_target_type(controller_id)


# --Assigned Distribution Set--

@router.put(
    '/{controller_id}/assigned_distribution_set',
    response_model=TargetCreated,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def assign_ds_to_target(
        controller_id: str,
        payload: AssignedDSPut,
        background_tasks: BackgroundTasks,
        service: TargetService = Depends(get_service)
) -> TargetCreated:
    """Назначает Distribution Set на целевое устройство (Target).
    Distribution Set и все назначенные на него Software Modules блокируются."""
    target_out, group_ids = await service.assign_ds_to_target(controller_id, payload)
    for gid in group_ids:
        background_tasks.add_task(enqueue_next_group_by_group_id, gid)
    return target_out


@router.get(
    '/{controller_id}/assigned_distribution_set',
    response_model=DistributionSetOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_assigned_distribution_set(controller_id: str,
                                        service: TargetService = Depends(get_service)
                                        ) -> DistributionSetOut:
    """Возвращает Distribution Set, назначенный на конкретный Target."""
    return await service.get_assigned_distribution_set(controller_id)


@router.delete(
    '/{controller_id}/assigned_distribution_set',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def unassign_ds_from_target(
    controller_id: str,
    background_tasks: BackgroundTasks,
    service: TargetService = Depends(get_service)
):
    """Удаляет назначение Distribution Set на устройство."""
    group_ids = await service.unassign_ds_from_target(controller_id)
    for gid in group_ids:
        background_tasks.add_task(enqueue_next_group_by_group_id, gid)


# --Auto Confirm--

@router.get(
    '/{controller_id}/auto_confirm',
    response_model=AutoconfirmStatus,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_auto_confirm(controller_id: str, service: TargetService = Depends(get_service)) -> AutoconfirmStatus:
    """Возвращает текущее значение AutoConfirm статуса на устройстве."""
    return await service.get_auto_confirm(controller_id)


@router.patch(
    '/{controller_id}/auto_confirm',
    status_code=status.HTTP_200_OK,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def change_auto_confirm(controller_id: str,
                              patch: AutoconfirmStatus,
                              service: TargetService = Depends(get_service)
                              ) -> TargetAutoconfirm:
    """Обновляет значение AutoConfirm статуса на устройстве."""
    return await service.change_auto_confirm(controller_id, patch)


# --Actions--

@router.get(
    '/{controller_id}/actions',
    response_model=list[ActionOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_targets_actions(controller_id: str, service: TargetService = Depends(get_service)) -> list[ActionOut]:
    """Возвращает всю историю Actions, вязанную с конкретным Target"""
    return await service.get_targets_actions(controller_id)


@router.get(
    '/{controller_id}/actions/{action_id}/status',
    response_model=ActionStatusOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_targets_action_status(controller_id: str,
                                    action_id: int,
                                    service: TargetService = Depends(get_service)
                                    ) -> ActionStatusOut:
    """Возвращает статус конкретного Action, связанного с конкретным Target."""
    return await service.get_targets_action_status(controller_id, action_id)


# --Target Metadata--

@router.post(
    '/{controller_id}/metadata',
    response_model=list[TargetMetadataOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[RequireWrite],
    responses={
        **CREATED,
        status.HTTP_400_BAD_REQUEST: {"description": "Duplicate keys in request"},
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Metadata keys already exist"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_list_of_target_metadata(
        payload: list[TargetMetadataCreate],
        controller_id: str,
        service: TargetMetadataService = Depends(get_metadata_service)
) -> list[TargetMetadataOut]:
    """Создает метаданные для конкретного Target."""
    return await service.create_list_of_target_metadata(controller_id, payload)


@router.get(
    '/{controller_id}/metadata',
    response_model=list[TargetMetadataOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_targets_metadata(controller_id: str,
                               service: TargetMetadataService = Depends(get_metadata_service)
                               ) -> list[TargetMetadataOut]:
    """Возвращает все метаданные, привязанные к конкретному Target."""
    return await service.get_targets_metadata(controller_id)


@router.put(
    '/{controller_id}/metadata/{metadata_key}',
    response_model=TargetMetadataOut,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def update_metadata(
        payload: TargetMetadataUpdate,
        controller_id: str,
        metadata_key: str,
        service: TargetMetadataService = Depends(get_metadata_service)
) -> TargetMetadataOut:
    """Обновляет значение metadata конкретного Target по key."""
    return await service.update_metadata(controller_id, metadata_key, payload)


@router.get(
    '/{controller_id}/metadata/{metadata_key}',
    response_model=TargetMetadataOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_single_metadata(controller_id: str,
                              metadata_key: str,
                              service: TargetMetadataService = Depends(get_metadata_service)
                              ) -> TargetMetadataOut:
    """Возвращает metadata c Target по key."""
    return await service.get_single_metadata(controller_id, metadata_key)


@router.delete(
    '/{controller_id}/metadata/{metadata_key}',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_targets_metadata(
        controller_id: str,
        metadata_key: str,
        service: TargetMetadataService = Depends(get_metadata_service)
):
    """Удаляет metadata с конкретного Target по key."""
    await service.delete_targets_metadata(controller_id, metadata_key)


@router.post(
    "/{controller_id}/regenerate_token",
    response_model=TargetCreated,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def regenerate_target_token(
    controller_id: str,
    service: TargetService = Depends(get_service)
) -> TargetCreated:
    """
    Генерирует новый токен для устройства. Старый токен перестаёт действовать.
    """
    return await service.regenerate_token(controller_id)