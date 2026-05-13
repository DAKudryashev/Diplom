from fastapi import APIRouter, status, File, UploadFile, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db

from app.schemas.artifacts import ArtifactOut
from app.schemas.software_modules import (
    SoftwareModuleCreate,
    SoftwareModuleCreated,
    SoftwareModuleOut,
    SoftwareModuleUpdate,
    AssignedSoftwareType,
)
from app.schemas.software_types import SoftwareTypeOut

from app.services.software_module_service import SoftwareModuleService

from app.models.user import UserORM
from app.core.security import require_role

from app.api.responses import CREATED, OK, VALIDATION_ERROR, NOT_FOUND, CONFLICT, NO_CONTENT


router = APIRouter(tags=["Software Modules & Artifacts"], prefix="/software_modules")


def get_service(db: AsyncSession = Depends(get_db)) -> SoftwareModuleService:
    return SoftwareModuleService(db)


@router.post(
    "",
    response_model=SoftwareModuleCreated,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **VALIDATION_ERROR
    }
)
async def create_software_module(
    payload: SoftwareModuleCreate,
    service: SoftwareModuleService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> SoftwareModuleCreated:
    """Создает Software Module"""
    return await service.create(payload, created_by=current_user.username)


@router.put(
    "/{software_id}",
    response_model=SoftwareModuleOut,
    status_code=status.HTTP_200_OK,
    responses={
        **OK,
        **NOT_FOUND,
        **VALIDATION_ERROR
    }
)
async def update_software_module(
    payload: SoftwareModuleUpdate,
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
) -> SoftwareModuleOut:
    """Обновляет параметры Software Module"""
    return await service.update(software_id, payload)


@router.get(
    "",
    response_model=list[SoftwareModuleOut],
    responses={
        **OK
    }
)
async def get_software_modules(
    service: SoftwareModuleService = Depends(get_service),
) -> list[SoftwareModuleOut]:
    """Возвращает список всех Software Modules в порядке создания"""
    return await service.get_all()


@router.get(
    "/{software_id}",
    response_model=SoftwareModuleOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_software_module_by_id(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
) -> SoftwareModuleOut:
    """Возвращает Software Module по ID"""
    return await service.get_by_id(software_id)


@router.delete(
    "/{software_id}/locked",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def unlock_software_module(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
):
    """
    Удаляет блокировку Software Module, если он заблокирован.
    Разблокированный модуль можно изменять.
    """
    await service.unlock(software_id)


@router.delete(
    "/{software_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        **CONFLICT
    }
)
async def delete_software_module(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
):
    """Удаление незаблокированного Software Module по ID (c рекурсивным удалением назначенных Artifacts)"""
    await service.delete(software_id)


@router.post(
    "/{software_id}/artifacts",
    response_model=ArtifactOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        **CREATED,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Cannot add artifact to locked software module"},
        status.HTTP_500_INTERNAL_SERVER_ERROR: {"description": "Upload failed"}
    }
)
async def upload_artifact(
    software_id: int,
    file: UploadFile = File(...),
    service: SoftwareModuleService = Depends(get_service),
    current_user: UserORM = Depends(require_role("write"))
) -> ArtifactOut:
    """
    Привязывает файл (Artifact) к Software Module.
    Сохраняет в s3 или local (в зависимости от указанного типа хранения).
    Создает в БД запись с metadata файла.
    (ВНИМАНИЕ: рекомендуется не смешивать типы хранения при работе, может вызвать ошибки.)
    """
    return await service.upload_artifact(software_id, file, created_by=current_user.username)


@router.get(
    "/{software_id}/artifacts",
    response_model=list[ArtifactOut],
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_artifacts_metadata(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
) -> list[ArtifactOut]:
    """
    Возвращает метаданные всех Artifacts отдельного Software Module.
    """
    return await service.get_artifacts(software_id)


@router.get(
    "/{software_id}/artifacts/{artifact_id}",
    response_model=ArtifactOut,
    responses={
        **OK,
        **NOT_FOUND
    }
)
async def get_artifact_metadata_by_id(
    software_id: int,
    artifact_id: int,
    service: SoftwareModuleService = Depends(get_service),
) -> ArtifactOut:
    """
    Возвращает метаданные одного Artifact, назначенного на один Software Module.
    """
    return await service.get_artifact_by_id(software_id, artifact_id)


@router.delete(
    "/{software_id}/artifacts/{artifact_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Cannot delete artifact from locked software module"},
    },
)
async def delete_artifact_by_id(
    software_id: int,
    artifact_id: int,
    service: SoftwareModuleService = Depends(get_service),
):
    """Удаление Artifact (включая сам файл и метаданные) по его ID и ID Software Module"""
    await service.delete_artifact(software_id, artifact_id)


@router.put(
    "/{software_id}/software_type",
    response_model=SoftwareModuleOut,
    status_code=status.HTTP_200_OK,
    responses={
        **OK,
        **NOT_FOUND,
        **CONFLICT,
        **VALIDATION_ERROR
    }
)
async def assign_software_module_type(
    software_id: int,
    payload: AssignedSoftwareType,
    service: SoftwareModuleService = Depends(get_service),
) -> SoftwareModuleOut:
    """Назначает тип (Software Type) на конкретный Software Module."""
    return await service.assign_type(software_id, payload)


@router.get(
    "/{software_id}/software_type",
    response_model=SoftwareTypeOut,
    responses={
        **OK,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Software Module does not have assigned Software Type"}
    }
)
async def get_assigned_software_type(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
) -> SoftwareTypeOut:
    """Возвращает тип (Software Module Type), назначенный на конкретный Software Module."""
    return await service.get_assigned_type(software_id)


@router.delete(
    "/{software_id}/software_type",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **NO_CONTENT,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Software Module does not have assigned software Type"},
    },
)
async def unassign_software_type(
    software_id: int,
    service: SoftwareModuleService = Depends(get_service),
):
    """Удаляет назначение Software Type на Software Module."""
    await service.unassign_type(software_id)