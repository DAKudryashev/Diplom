from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.software_types import (
    SoftwareTypeCreate,
    SoftwareTypeUpdate,
    SoftwareTypeOut,
)

from app.services.software_type_service import SoftwareTypeService


router = APIRouter(
    tags=['Software Modules Types'],
    prefix='/software_type'
)


def get_service(
    db: AsyncSession = Depends(get_db)
) -> SoftwareTypeService:
    return SoftwareTypeService(db)


@router.post(
    '',
    response_model=SoftwareTypeOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        201: {"description": "Software Type created"},
        409: {"description": "Software Type name already exists"},
    },
)
async def create_software_type(
    payload: SoftwareTypeCreate,
    service: SoftwareTypeService = Depends(get_service)
) -> SoftwareTypeOut:
    """Создает тип Software Module."""
    return await service.create(payload)


@router.put(
    '/{software_type_id}',
    response_model=SoftwareTypeOut,
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Software Type updated"},
        404: {"description": "Software Type not found"},
        409: {"description": "Software Type name already exists"},
    },
)
async def update_software_type(
    software_type_id: int,
    payload: SoftwareTypeUpdate,
    service: SoftwareTypeService = Depends(get_service)
) -> SoftwareTypeOut:
    """Обновляет параметры типа Software Module по его ID"""
    return await service.update(software_type_id, payload)


@router.get(
    '',
    response_model=list[SoftwareTypeOut],
    responses={
        200: {"description": "List of Software Types"},
    },
)
async def get_software_types(
    service: SoftwareTypeService = Depends(get_service)
) -> list[SoftwareTypeOut]:
    """Возвращает список типов Software Module."""
    return await service.get_all()


@router.get(
    '/{software_type_id}',
    response_model=SoftwareTypeOut,
    responses={
        200: {"description": "Software Type found"},
        404: {"description": "Software Type not found"},
    },
)
async def get_software_type_by_id(
    software_type_id: int,
    service: SoftwareTypeService = Depends(get_service)
) -> SoftwareTypeOut:
    """Возвращает Software Type по его id."""
    return await service.get_by_id(software_type_id)


@router.delete(
    '/{software_type_id}',
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        204: {"description": "Software Type deleted"},
        404: {"description": "software Type not found"},
        409: {"description": "Cannot delete Software Type in use"},
    },
)
async def delete_software_type(
    software_type_id: int,
    service: SoftwareTypeService = Depends(get_service)
):
    """Удаляет software Set Type."""
    await service.delete(software_type_id)