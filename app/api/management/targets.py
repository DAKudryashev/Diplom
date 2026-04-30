from fastapi import APIRouter, status, Depends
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

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, CONFLICT, NO_CONTENT


router = APIRouter(tags=['Targets'], prefix='/targets')


# --CRUD--

@router.post(
    '',
    response_model=TargetCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_409_CONFLICT: {"description": "controller_id already exists"},
        **VALIDATION_ERROR
    }
)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    """Создает целевое устройство (Target)."""
    service = TargetService(db)
    return await service.create_target(payload)


@router.put(
    '/{controller_id}',
    response_model=TargetCreated,
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Target with such controller_id already exists"},
        **VALIDATION_ERROR
    }
)
async def update_target(controller_id: str,
                        payload: TargetUpdate,
                        db: AsyncSession = Depends(get_db)
                        ) -> TargetCreated:
    """Обновляет параметры Target."""
    service = TargetService(db)
    return await service.update_target(controller_id, payload)


@router.get(
    '',
    response_model=list[TargetCreated],
    responses={
        **OK
    }
)
async def get_targets(db: AsyncSession = Depends(get_db)) -> list[TargetCreated]:
    """
    Возвращает список всех целевых устройств в порядке создания
    (исключая мягко удаленные).
    """
    service = TargetService(db)
    return await service.get_targets()


@router.get(
    '/{controller_id}',
    response_model=TargetCreated,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_target_by_id(controller_id: str, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    """Возвращает девайс по controller_ID."""
    service = TargetService(db)
    return await service.get_target_by_id(controller_id)


@router.delete(
    '/{controller_id}',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND
    }
)
async def delete_target(controller_id: str, soft: bool = False, db: AsyncSession = Depends(get_db)):
    """
    Удаляет девайс по controller_ID (soft=true - оставит запись в БД, Actions отменяются;
    soft=false|null - полностью удалит устройство со всеми связанными Actions).
    """
    service = TargetService(db)
    await service.delete_target(controller_id, soft)


# --Target Types--

@router.put(
    '/{controller_id}/target_type',
    response_model=TargetCreated,
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR
    }
)
async def assign_target_type(controller_id: str,
                             payload: AssignedTType,
                             db: AsyncSession = Depends(get_db)
                             ) -> TargetCreated:
    """Назначает тип устройства (Target Type) на конкретное устройство (Target)."""
    service = TargetService(db)
    return await service.assign_target_type(controller_id, payload)


@router.get(
    '/{controller_id}/target_type',
    response_model=TargetTypeOut,
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Target does not have assigned Target Type"}
    }
)
async def get_assigned_target_type(controller_id: str, db: AsyncSession = Depends(get_db)) -> TargetTypeOut:
    """Возвращает назначенный на конкретное устройство Target Type."""
    service = TargetService(db)
    return await service.get_assigned_target_type(controller_id)


@router.delete(
    '/{controller_id}/target_type',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def unassign_target_type(controller_id: str, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Target Type на устройство (Target)."""
    service = TargetService(db)
    await service.unassign_target_type(controller_id)


# --Assigned Distribution Set--

@router.put(
    '/{controller_id}/assignedDS',
    response_model=TargetCreated,
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR
    }
)
async def assign_ds_to_target(controller_id: str,
                              payload: AssignedDSPut,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetCreated:
    """Назначает Distribution Set на целевое устройство (Target).
    Distribution Set и все назначенные на него Software Modules блокируются."""
    service = TargetService(db)
    return await service.assign_ds_to_target(controller_id, payload)


@router.get(
    '/{controller_id}/assignedDS',
    response_model=DistributionSetOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_assigned_distribution_set(controller_id: str, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    """Возвращает Distribution Set, назначенный на конкретный Target."""
    service = TargetService(db)
    return await service.get_assigned_distribution_set(controller_id)


@router.delete(
    '/{controller_id}/assignedDS',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND
    }
)
async def unassign_ds_from_target(controller_id: str, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Distribution Set на устройство."""
    service = TargetService(db)
    await service.unassign_ds_from_target(controller_id)


# --Auto Confirm--

@router.get(
    '/{controller_id}/auto_confirm',
    response_model=AutoconfirmStatus,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_auto_confirm(controller_id: str, db: AsyncSession = Depends(get_db)) -> AutoconfirmStatus:
    """Возвращает текущее значение AutoConfirm статуса на устройстве."""
    service = TargetService(db)
    return await service.get_auto_confirm(controller_id)


@router.patch(
    '/{controller_id}/auto_confirm',
    status_code=status.HTTP_200_OK,
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR
    }
)
async def change_auto_confirm(controller_id: str,
                              patch: AutoconfirmStatus,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetAutoconfirm:
    """Обновляет значение AutoConfirm статуса на устройстве."""
    service = TargetService(db)
    return await service.change_auto_confirm(controller_id, patch)


# --Actions--

@router.get(
    '/{controller_id}/actions',
    response_model=list[ActionOut],
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_targets_actions(controller_id: str, db: AsyncSession = Depends(get_db)) -> list[ActionOut]:
    """Возвращает всю историю Actions, вязанную с конкретным Target"""
    service = TargetService(db)
    return await service.get_targets_actions(controller_id)


@router.get(
    '/{controller_id}/actions/{action_id}/status',
    response_model=ActionStatusOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_targets_action_status(controller_id: str,
                                    action_id: int,
                                    db: AsyncSession = Depends(get_db)
                                    ) -> ActionStatusOut:
    """Возвращает статус конкретного Action, связанного с конкретным Target."""
    service = TargetService(db)
    return await service.get_targets_action_status(controller_id, action_id)


# --Target Metadata--

@router.post(
    '/{controller_id}/metadata',
    response_model=list[TargetMetadataOut],
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_400_BAD_REQUEST: {"description": "Duplicate keys in request"},
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Metadata keys already exist"},
        **VALIDATION_ERROR
    }
)
async def create_list_of_target_metadata(
        payload: list[TargetMetadataCreate],
        controller_id: str,
        db: AsyncSession = Depends(get_db)
) -> list[TargetMetadataOut]:
    """Создает метаданные для конкретного Target."""
    service = TargetMetadataService(db)
    return await service.create_list_of_target_metadata(controller_id, payload)


@router.get(
    '/{controller_id}/metadata',
    response_model=list[TargetMetadataOut],
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_targets_metadata(controller_id: str, db: AsyncSession = Depends(get_db)) -> list[TargetMetadataOut]:
    """Возвращает все метаданные, привязанные к конкретному Target."""
    service = TargetMetadataService(db)
    return await service.get_targets_metadata(controller_id)


@router.put(
    '/{controller_id}/metadata/{metadata_key}',
    response_model=TargetMetadataOut,
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR
    }
)
async def update_metadata(
        payload: TargetMetadataUpdate,
        controller_id: str,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
) -> TargetMetadataOut:
    """Обновляет значение metadata конкретного Target по key."""
    service = TargetMetadataService(db)
    return await service.update_metadata(controller_id, metadata_key, payload)


@router.get(
    '/{controller_id}/metadata/{metadata_key}',
    response_model=TargetMetadataOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_single_metadata(controller_id: str,
                              metadata_key: str,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetMetadataOut:
    """Возвращает metadata c Target по key."""
    service = TargetMetadataService(db)
    return await service.get_single_metadata(controller_id, metadata_key)


@router.delete(
    '/{controller_id}/metadata/{metadata_key}',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
    }
)
async def delete_targets_metadata(
        controller_id: str,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
):
    """Удаляет metadata с конкретного Target по key."""
    service = TargetMetadataService(db)
    await service.delete_targets_metadata(controller_id, metadata_key)