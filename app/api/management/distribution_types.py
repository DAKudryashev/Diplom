from fastapi import APIRouter, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.distribution_types import (
    DistributionTypeCreate,
    DistributionTypeUpdate,
    DistributionTypeOut,
    LinkRequest,
    SoftwareTypeWithMandatoryOut,
)

from app.services.distribution_type_service import DistributionTypeService

from app.models.user import UserORM
from app.core.security import require_role, RequireWrite, RequireRead

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, NO_CONTENT, UNAUTHORIZED, FORBIDDEN


router = APIRouter(
    tags=["Distribution Set Types"], prefix="/distribution_types")


def get_service(
    db: AsyncSession = Depends(get_db),
) -> DistributionTypeService:
    return DistributionTypeService(db)


@router.post(
    "",
    response_model=DistributionTypeOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_409_CONFLICT: {"description": "Distribution Type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def create_distribution_type(
    payload: DistributionTypeCreate,
    service: DistributionTypeService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> DistributionTypeOut:
    """Создает тип Distribution Set."""
    return await service.create(payload, created_by=current_user.username)


@router.put(
    "/{distribution_type_id}",
    response_model=DistributionTypeOut,
    status_code=status.HTTP_200_OK,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Distribution Type name already exists"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def update_distribution_type(
    distribution_type_id: int,
    payload: DistributionTypeUpdate,
    service: DistributionTypeService = Depends(get_service),
) -> DistributionTypeOut:
    """Обновляет параметры типа Distribution Set по его ID"""
    return await service.update(
        distribution_type_id,
        payload,
    )


@router.get(
    "",
    response_model=list[DistributionTypeOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_distribution_types(
    service: DistributionTypeService = Depends(get_service),
) -> list[DistributionTypeOut]:
    """Возвращает список типов Distribution Set."""
    return await service.get_all()


@router.get(
    "/{distribution_type_id}",
    response_model=DistributionTypeOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_distribution_type_by_id(
    distribution_type_id: int,
    service: DistributionTypeService = Depends(get_service),
) -> DistributionTypeOut:
    """Возвращает Distribution Type по его id."""
    return await service.get_by_id(distribution_type_id)


@router.delete(
    "/{distribution_type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "description": (
                "Cannot delete locked Distribution Type "
                "or Distribution Type in use"
            )
        },
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_distribution_type(
    distribution_type_id: int,
    service: DistributionTypeService = Depends(get_service),
):
    """Удаляет Distribution Set Type."""
    await service.delete(distribution_type_id)


@router.delete(
    "/{distribution_type_id}/locked",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {
            "description": (
                "Distribution Type already unlocked "
                "or linked Distributions are still locked"
            )
        },
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def unlock_distribution_type(
    distribution_type_id: int,
    service: DistributionTypeService = Depends(get_service),
):
    """Разблокирует Distribution Type"""
    await service.unlock(distribution_type_id)


@router.post(
    "/{distribution_type_id}/software_module_types",
    status_code=status.HTTP_200_OK,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Some Software Module Types not found"},
        **VALIDATION_ERROR,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def add_link_software_module_types(
    distribution_type_id: int,
    payload: LinkRequest,
    service: DistributionTypeService = Depends(get_service),
):
    """Добавляет список обязательных и опциональных связей с типами Software Modules"""
    return await service.add_links(
        distribution_type_id,
        payload,
    )


@router.get(
    "/{distribution_type_id}/software_module_types",
    response_model=list[SoftwareTypeWithMandatoryOut],
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_linked_software_types(
    distribution_type_id: int,
    service: DistributionTypeService = Depends(get_service),
) -> list[SoftwareTypeWithMandatoryOut]:
    """Возвращает список обязательных и опциональных связей с типами Software Modules"""
    return await service.get_links(distribution_type_id)


@router.get(
    "/{distribution_type_id}/software_module_types/{software_type_id}",
    response_model=SoftwareTypeWithMandatoryOut,
    dependencies=[RequireRead],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def get_linked_software_type(
    distribution_type_id: int,
    software_type_id: int,
    service: DistributionTypeService = Depends(get_service),
) -> SoftwareTypeWithMandatoryOut:
    """Возвращает (при наличии) связь между конкретными Distribution Set Type и Software Module Type."""
    return await service.get_link(
        distribution_type_id,
        software_type_id,
    )


@router.delete(
    "/{distribution_type_id}/software_module_types/{software_type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RequireWrite],
    responses={
        **OK,
        **NOT_FOUND,
        **UNAUTHORIZED,
        **FORBIDDEN
    }
)
async def delete_linked_software_type(
    distribution_type_id: int,
    software_type_id: int,
    service: DistributionTypeService = Depends(get_service),
):
    """Удаляет (при наличии) связь между конкретными Distribution Set Type и Software Module Type."""
    await service.delete_link(
        distribution_type_id,
        software_type_id,
    )