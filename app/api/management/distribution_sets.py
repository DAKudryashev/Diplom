from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.distribution_sets import (
    DistributionSetCreate,
    DistributionSetOut,
    DistributionSetUpdate,
    DistributionSetCreated,
    AssignedSMPut,
    DistributionMetadataCreate,
    DistributionMetadataUpdate,
    DistributionMetadataOut,
    AssignedDSType,
)
from app.services.distribution_set_service import DistributionSetService
from app.services.distribution_metadata_service import DistributionMetadataService

from app.schemas.distribution_types import DistributionTypeOut
from app.schemas.software_modules import SoftwareModuleCreated

from app.models.user import UserORM
from app.core.security import require_role

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, CONFLICT, NO_CONTENT


router = APIRouter(prefix="/distribution_sets", tags=["Distribution Sets"])


def get_service(db: AsyncSession = Depends(get_db)) -> DistributionSetService:
    return DistributionSetService(db)


def get_metadata_service(db: AsyncSession = Depends(get_db)) -> DistributionMetadataService:
    return DistributionMetadataService(db)


@router.post(
    "",
    response_model=DistributionSetCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **VALIDATION_ERROR
    }
)
async def create_distribution(
    payload: DistributionSetCreate,
    service: DistributionSetService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> DistributionSetCreated:
    """Создает Distribution Set."""
    return await service.create(payload, created_by=current_user.username)


@router.put(
    "/{distribution_id}",
    response_model=DistributionSetOut,
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR
    }
)
async def update_distribution_set(
    distribution_id: int,
    payload: DistributionSetUpdate,
    service: DistributionSetService = Depends(get_service)
) -> DistributionSetOut:
    """Обновляет параметры Distribution Set."""
    return await service.update(distribution_id, payload)


@router.get(
    "",
    response_model=list[DistributionSetOut],
    responses={
        **OK
    }
)
async def get_distributions(
    service: DistributionSetService = Depends(get_service)
) -> list[DistributionSetOut]:
    """Возвращает список всех Distribution Set (кроме мягко удаленных)."""
    return await service.get_all()


@router.get(
    "/{distribution_id}",
    response_model=DistributionSetOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_distribution_by_id(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
) -> DistributionSetOut:
    """Возвращает Distribution Set по его ID."""
    return await service.get_by_id(distribution_id)


@router.delete(
    "/{distribution_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Distribution Set locked"}
    }
)
async def delete_distribution_set(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
):
    """Удаляет Distribution Set."""
    await service.delete(distribution_id)


@router.delete(
    "/{distribution_id}/locked",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def unlock_distribution_set(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
):
    """Разблокирует Distribution Set."""
    await service.unlock(distribution_id)


# --Distribution Set Types--

@router.put(
    "/{distribution_id}/distribution_type",
    response_model=DistributionSetOut,
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR
    }
)
async def assign_distribution_set_type(
    distribution_id: int,
    payload: AssignedDSType,
    service: DistributionSetService = Depends(get_service)
) -> DistributionSetOut:
    """Назначает тип на Distribution Set."""
    return await service.assign_type(distribution_id, payload)


@router.get(
    "/{distribution_id}/distribution_type",
    response_model=DistributionTypeOut,
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Distribution Set has no assigned type"}
    }
)
async def get_assigned_distribution_type(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
) -> DistributionTypeOut:
    """Возвращает назначенный тип Distribution Set."""
    return await service.get_assigned_type(distribution_id)


@router.delete(
    "/{distribution_id}/distribution_type",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def unassign_distribution_set_type(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
):
    """Удаляет назначение типа."""
    await service.unassign_type(distribution_id)


# --Assigned Software Modules--

@router.put(
    "/{distribution_id}/assigned_software_modules",
    response_model=DistributionSetOut,
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR
    }
)
async def assign_software_to_distribution_set(
    distribution_id: int,
    payload: AssignedSMPut,
    service: DistributionSetService = Depends(get_service)
) -> DistributionSetOut:
    """Назначает Software Module на Distribution Set."""
    return await service.assign_software(distribution_id, payload)


@router.get(
    "/{distribution_id}/assigned_software_modules",
    response_model=list[SoftwareModuleCreated],
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_assigned_software_modules(
    distribution_id: int,
    service: DistributionSetService = Depends(get_service)
) -> list[SoftwareModuleCreated]:
    """Возвращает список Software Modules, назначенных на конкретный Distribution Set."""
    return await service.get_assigned_software_modules(distribution_id)


@router.delete(
    "/{distribution_id}/assigned_software_modules/{software_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def unassign_software_from_distribution_set(
    distribution_id: int,
    software_id: int,
    service: DistributionSetService = Depends(get_service)
):
    """Удаляет назначение Software Module."""
    await service.unassign_software(distribution_id, software_id)


# --Distribution Sets Metadata--

@router.post(
    "/{distribution_id}/metadata",
    response_model=list[DistributionMetadataOut],
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        status.HTTP_400_BAD_REQUEST: {"description": "Duplicate keys in request"},
        **VALIDATION_ERROR,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Metadata keys already exist"},
    }
)
async def create_list_of_target_metadata(
    distribution_id: int,
    payload: list[DistributionMetadataCreate],
    service: DistributionMetadataService = Depends(get_metadata_service)
) -> list[DistributionMetadataOut]:
    """Создает metadata для Distribution Set."""
    return await service.create_many(distribution_id, payload)


@router.get(
    "/{distribution_id}/metadata",
    response_model=list[DistributionMetadataOut],
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_targets_metadata(
    distribution_id: int,
    service: DistributionMetadataService = Depends(get_metadata_service)
) -> list[DistributionMetadataOut]:
    """Возвращает metadata Distribution Set."""
    return await service.get_all(distribution_id)


@router.put(
    "/{distribution_id}/metadata/{metadata_key}",
    response_model=DistributionMetadataOut,
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR
    }
)
async def update_metadata(
    distribution_id: int,
    metadata_key: str,
    payload: DistributionMetadataUpdate,
    service: DistributionMetadataService = Depends(get_metadata_service)
) -> DistributionMetadataOut:
    """Обновляет metadata."""
    return await service.update(
        distribution_id,
        metadata_key,
        payload,
    )


@router.get(
    "/{distribution_id}/metadata/{metadata_key}",
    response_model=DistributionMetadataOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_single_metadata(
    distribution_id: int,
    metadata_key: str,
    service: DistributionMetadataService = Depends(get_metadata_service)
) -> DistributionMetadataOut:
    """Возвращает metadata по key."""
    return await service.get_one(
        distribution_id,
        metadata_key,
    )


@router.delete(
    "/{distribution_id}/metadata/{metadata_key}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND
    }
)
async def delete_targets_metadata(
    distribution_id: int,
    metadata_key: str,
    service: DistributionMetadataService = Depends(get_metadata_service)
):
    """Удаляет metadata."""
    await service.delete(
        distribution_id,
        metadata_key,
    )