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


router = APIRouter(tags=['Targets'], prefix='/targets')


# --CRUD--

@router.post(
    '',
    response_model=TargetCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"description": "Target created"},
        409: {"description": "controller_id already exists"},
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
        200: {"description": "Target updated"},
        404: {"description": "Target not found"},
        409: {"description": "Target with such controller_id already exists"},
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
    responses={200: {"description": "Targets list"}}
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
        200: {"description": "Target found"},
        404: {"description": "Target not found"},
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
        204: {"description": "Target deleted"},
        404: {"description": "Target not found"},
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
        200: {"description": "Target type assigned"},
        404: {"description": "Target or Target Type not found"},
        409: {"description": "Conflict with assignment"},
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
        200: {"description": "Target type returned"},
        404: {"description": "Target or Target Type not found"},
        409: {"description": "Target does not have assigned Target Type"},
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
        204: {"description": "Target type unassigned"},
        404: {"description": "Target or Target Type not found"},
        409: {"description": "Conflict"},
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
        200: {"description": "Distribution Set assigned to Target"},
        404: {"description": "Target / Distribution Set / related сущности not found"},
        409: {"description": "Conflict (already assigned / incompatible / rules violation)"}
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
        200: {"description": "Distribution set returned"},
        404: {"description": "Target or Distribution Set not found"},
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
        204: {"description": "Distribution set unassigned"},
        404: {"description": "Target or DS not found"},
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
        200: {"description": "Auto-confirm status"},
        404: {"description": "Target not found"}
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
        200: {"description": "Target auto-confirm status patched"},
        404: {"description": "Target not found"}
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
        200: {"description": "List of Actions"},
        404: {"description": "Target not found"}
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
        200: {"description": "Action status"},
        404: {"description": "Target or Action not found"}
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
        201: {"description": "Metadata created"},
        400: {"description": "Duplicate keys in request"},
        404: {"description": "Target not found"},
        409: {"description": "Metadata keys already exist"},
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
        200: {"description": "Metadata list"},
        404: {"description": "Target not found"},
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
        200: {"description": "Metadata updated"},
        404: {"description": "Target or Metadata not found"},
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
        200: {"description": "Metadata returned"},
        404: {"description": "Target or Metadata not found"},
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
        204: {"description": "Metadata deleted"},
        404: {"description": "Target or Metadata not found"},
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