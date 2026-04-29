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


router = APIRouter(tags=['Target Types'], prefix='/target_types')


def get_service(db: AsyncSession = Depends(get_db)):
    return TargetTypeService(db)


@router.post(
    '',
    response_model=TargetTypeOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"description": "Target Type created"},
        409: {"description": "Target type name already exists"},
    }
)
async def create_target_type(
    payload: TargetTypeCreate,
    service: TargetTypeService = Depends(get_service)
) -> TargetTypeOut:
    """Создает тип устройства."""
    return await service.create_target_type(payload)


@router.put(
    '/{target_type_id}',
    response_model=TargetTypeOut,
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Target Type updated"},
        404: {"description": "Target Type not found"},
        409: {"description": "Target type name already exists"},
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
    responses={
        200: {"description": "List of target types"},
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
    responses={
        200: {"description": "Target Type found"},
        404: {"description": "Target Type not found"},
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
    responses={
        204: {"description": "Target Type deleted"},
        404: {"description": "Target Type not found"},
        409: {"description": "Cannot delete locked/in use Target Type"},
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
    responses={
        204: {"description": "Target Type unlocked"},
        404: {"description": "Target Type not found"},
        409: {"description": "Unlock conflict"},
    }
)
async def unlock_target_type(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
):
    """Разблокирует Target Type."""
    await service.unlock_target_type(target_type_id)


@router.post(
    '/{target_type_id}/compatible_DS_types',
    response_model=list[DistributionTypeOut],
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"description": "Compatibility added"},
        404: {"description": "Target Type not found"},
        409: {"description": "Some distribution set types not found"},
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
    '/{target_type_id}/compatible_DS_types',
    response_model=list[DistributionTypeOut],
    responses={
        200: {"description": "Compatible distribution types list"},
        404: {"description": "Target Type not found"},
    }
)
async def get_compatible_distribution_set_types(
    target_type_id: int,
    service: TargetTypeService = Depends(get_service)
) -> list[DistributionTypeOut]:
    return await service.get_compatible_distribution_set_types(target_type_id)


@router.delete(
    '/{target_type_id}/compatible_DS_types/{ds_type_id}',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        204: {"description": "Compatibility removed"},
        404: {
            "description": (
                "Target Type / Distribution Set Type / "
                "Compatibility relationship not found"
            )
        },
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