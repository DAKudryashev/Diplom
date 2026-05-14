from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.software_types import (
    SoftwareTypeCreate,
    SoftwareTypeUpdate,
    SoftwareTypeOut,
)

from app.services.software_type_service import SoftwareTypeService

from app.models.user import UserORM
from app.core.security import require_role, RequireWrite, RequireRead

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, NO_CONTENT, UNAUTHORIZED, FORBIDDEN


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
        **CREATED,
        status.HTTP_409_CONFLICT: {"description": "Software Type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_software_type(
    payload: SoftwareTypeCreate,
    service: SoftwareTypeService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> SoftwareTypeOut:
    """Создает тип Software Module."""
    return await service.create(payload, created_by=current_user.username)


@router.put(
    '/{software_type_id}',
    response_model=SoftwareTypeOut,
    status_code=status.HTTP_200_OK,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Software Type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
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
    dependencies=[RequireRead],
    responses={
        **OK,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_software_types(
    service: SoftwareTypeService = Depends(get_service)
) -> list[SoftwareTypeOut]:
    """Возвращает список типов Software Module."""
    return await service.get_all()


@router.get(
    '/{software_type_id}',
    response_model=SoftwareTypeOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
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
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Cannot delete Software Type in use"},
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_software_type(
    software_type_id: int,
    service: SoftwareTypeService = Depends(get_service)
):
    """Удаляет software Set Type."""
    await service.delete(software_type_id)