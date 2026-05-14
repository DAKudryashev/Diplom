from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.target_types import (
    TargetTypeOut,
    TargetTypeCreate,
    TargetTypeUpdate,
    CompatibleDSTypes
)
from app.schemas.distribution_types import DistributionTypeOut

from app.services.target_type_service import TargetTypeService

from app.models.user import UserORM
from app.core.security import require_role, RequireWrite, RequireRead

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, CONFLICT, NO_CONTENT, UNAUTHORIZED, FORBIDDEN


router = APIRouter(tags=['Target Types'], prefix='/target_types')


def get_service(db: AsyncSession = Depends(get_db)):
    return TargetTypeService(db)


@router.post(
    '',
    response_model=TargetTypeOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_409_CONFLICT: {"description": "Target type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_target_type(
    payload: TargetTypeCreate,
    service: TargetTypeService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> TargetTypeOut:
    """Создает тип устройства."""
    return await service.create_target_type(payload, created_by=current_user.username)


@router.put(
    '/{target_type_id}',
    response_model=TargetTypeOut,
    status_code=status.HTTP_200_OK,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Target type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def update_target_type(
    target_type_id: int,
    payload: TargetTypeUpdate,
    service: TargetTypeService = Depends(get_service)
) -> TargetTypeOut:
    """Обновляет параметры типа устройств по его ID"""
    return await service.update_target_type(target_type_id, payload)


@router.get(
    '',
    response_model=list[TargetTypeOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_target_types(
    service: TargetTypeService = Depends(get_service)
) -> list[TargetTypeOut]:
    """Возвращает список типов устройств."""
    return await service.get_target_types()


@router.get(
    '/{target_type_id}',
    response_model=TargetTypeOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_target_type_by_id(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
) -> TargetTypeOut:
    """Возвращает тип устройства по его ID."""
    return await service.get_target_type_by_id(target_type_id)


@router.delete(
    '/{target_type_id}',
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
async def delete_target_type(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
):
    """Удаляет тип устройства по его ID."""
    await service.delete_target_type(target_type_id)


@router.delete(
    '/{target_type_id}/locked',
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
async def unlock_target_type(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
):
    """Разблокирует Target Type."""
    await service.unlock_target_type(target_type_id)


@router.post(
    '/{target_type_id}/compatible_distribution_set_types',
    response_model=list[DistributionTypeOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[RequireWrite],
    responses={
        **CREATED,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Some distribution set types not found"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def add_compatible_distribution_set_types(
    target_type_id: int,
    payload: CompatibleDSTypes,
    service: TargetTypeService = Depends(get_service)
) -> list[DistributionTypeOut]:
    return await service.add_compatible_distribution_set_types(
        target_type_id,
        payload
    )


@router.get(
    '/{target_type_id}/compatible_distribution_set_types',
    response_model=list[DistributionTypeOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_compatible_distribution_set_types(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
) -> list[DistributionTypeOut]:
    return await service.get_compatible_distribution_set_types(target_type_id)


@router.delete(
    '/{target_type_id}/compatible_distribution_set_types/{ds_type_id}',
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_compatible_distribution_set_type(
    target_type_id: int,
    ds_type_id: int,
    service: TargetTypeService = Depends(get_service)
):
    await service.delete_compatible_distribution_set_type(
        target_type_id,
        ds_type_id
    )