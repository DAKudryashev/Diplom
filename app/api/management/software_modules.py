from fastapi import APIRouter, status, HTTPException, File, UploadFile, Depends
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from app.models.software_module import SoftwareModuleORM
from app.models.artifact import ArtifactORM
from app.models.action import ActionORM, ActionStatus
from app.models.distribution_set import DistributionSetORM
from app.models.software_type import SoftwareTypeORM

from app.schemas.artifacts import ArtifactOut
from app.schemas.software_modules import (SoftwareModuleCreate, SoftwareModuleCreated,
                                          SoftwareModuleOut, SoftwareModuleUpdate, AssignedSoftwareType)
from app.schemas.software_types import SoftwareTypeOut
from app.db.session import get_db
from app.services.artifact_storage import StorageFactory
from app.core.config import settings


router = APIRouter(tags=['Software Modules & Artifacts'], prefix='/rest/v1/software_modules')

@router.post('', response_model=SoftwareModuleCreated, status_code=status.HTTP_201_CREATED)
async def create_software_module(payload: SoftwareModuleCreate,
                                 db: AsyncSession = Depends(get_db)) -> SoftwareModuleCreated:
    """Создает Software Module"""
    software = SoftwareModuleORM(
        name=payload.name,
        version=payload.version,
        description=payload.description
    )

    db.add(software)
    await db.commit()
    await db.refresh(software)

    return SoftwareModuleCreated.model_validate(software)

@router.put('/{software_id}', response_model=SoftwareModuleOut, status_code=status.HTTP_200_OK)
async def update_software_module(payload: SoftwareModuleUpdate,
                                 software_id: int,
                                 db: AsyncSession = Depends(get_db)
                                 ) -> SoftwareModuleOut:
    """Обновляет параметры Software Module"""
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail='Software Module not found')

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(software, key, value)
    software.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(software)

    return SoftwareModuleOut.model_validate(software)



@router.get('', response_model=list[SoftwareModuleOut])
async def get_software_modules(db: AsyncSession = Depends(get_db)) -> list[SoftwareModuleOut]:
    """Возвращает список всех Software Modules в порядке создания"""
    statement = (
        select(SoftwareModuleORM)
        .order_by(SoftwareModuleORM.created_at.desc())
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    return [SoftwareModuleOut.model_validate(software) for software in res.scalars().all()]


@router.get('/{software_id}', response_model=SoftwareModuleOut)
async def get_software_module_by_id(software_id: int, db: AsyncSession = Depends(get_db)) -> SoftwareModuleOut:
    """Возвращает Software Module по ID"""
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id==software_id)
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail='Software Module not found')

    return SoftwareModuleOut.model_validate(software)


@router.delete('/{software_id}/locked', status_code=status.HTTP_204_NO_CONTENT)
async def set_unlocked_software_module(software_id: int, db: AsyncSession = Depends(get_db)):
    """
    Удаляет блокировку Software Module, если он заблокирован.
    Разблокированный модуль можно изменять.
    """
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.distribution_sets))
        .where(SoftwareModuleORM.id == software_id)
    )
    result = await db.execute(statement)
    software = result.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")
    if not software.locked:
        raise HTTPException(status_code=409, detail="Software module is already unlocked")

    for ds in software.distribution_sets:
        if ds.locked:
            raise HTTPException(status_code=409, detail=("Cannot unlock Software Module"
                                                        " that assigned to locked Distribution Set "
                                                         "(it may have active Actions)"))

    software.locked = False
    software.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(software)


@router.delete('/{software_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_software_module(software_id: int, db: AsyncSession = Depends(get_db)):
    """Удаление незаблокированного Software Module по ID (c рекурсивным удалением назначенных Artifacts)"""
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="software module not found")
    if software.locked:
        raise HTTPException(status_code=409, detail="Cannot delete locked Software Module. It may have active Actions")

    # Удаление Artifacts
    storage = StorageFactory.get_storage()

    for artifact in software.artifacts:
        try:
            await storage.delete_file(artifact.storage_path)
        except Exception as e:
            # Логируем ошибку, не прерывая удаление остальных файлов
            print(f"Error deleting file {artifact.storage_path}: {e}")

    await db.delete(software)
    await db.commit()


@router.post('/{software_id}/artifacts',
             response_model=ArtifactOut,
             status_code=status.HTTP_201_CREATED)
async def upload_artifact(
    software_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
) -> ArtifactOut:
    """
    Привязывает файл (Artifact) к Software Module.
    Сохраняет в s3 или local (в зависимости от указанного типа хранения).
    Создает в БД запись с metadata файла.
    (ВНИМАНИЕ: рекомендуется не смешивать типы хранения при работе, может вызвать ошибки.)
    """
    software = await db.get(SoftwareModuleORM, software_id)
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")
    if software.locked:
        raise HTTPException(status_code=409, detail=("Cannot add artifact to locked software module. "
                                                    "It may have active Actions"))


    result = await db.execute(text("SELECT nextval('artifacts_id_seq')"))
    next_id = result.scalar_one()
    storage = StorageFactory.get_storage()
    meta = None
    try:
        meta = await storage.save_file(file, str(next_id))
        artifact = ArtifactORM(
            id=next_id,
            filename=meta["original_filename"],
            size=meta["size"],
            sha256=meta["sha256"],
            storage_kind=settings.STORAGE_KIND,
            storage_path=meta["storage_path"],
            download_url=storage.get_download_url(meta["storage_path"]),   # может быть предварительным
            software_module_id=software_id,
        )

        db.add(artifact)
        software.artifacts_count += 1
        software.updated_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(artifact)

        return ArtifactOut.model_validate(artifact)

    except Exception as e:
        if meta:
            await storage.delete_file(meta["storage_path"])
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Upload failed. Error: {e}")


@router.get('/{software_id}/artifacts', response_model=list[ArtifactOut])
async def get_artifacts_metadata(software_id: int, db: AsyncSession = Depends(get_db)) -> list[ArtifactOut]:
    """
    Возвращает метаданные всех Artifacts отдельного Software Module.
    """
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id==software_id)
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software Module not found")

    res = await db.execute(select(ArtifactORM).where(ArtifactORM.software_module_id==software_id))
    artifacts = res.scalars().all()

    return [ArtifactOut.model_validate(artifact) for artifact in artifacts]


@router.get('/{software_id}/artifacts/{artifact_id}', response_model=ArtifactOut)
async def get_artifact_metadata_by_id(software_id: int,
                                      artifact_id: int,
                                      db: AsyncSession = Depends(get_db)
                                      ) -> ArtifactOut:
    """
    Возвращает метаданные одного Artifact, назначенного на один Software Module.
    """
    # Проверка Software Module
    res = await db.execute(select(SoftwareModuleORM).where(SoftwareModuleORM.id == software_id))
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    # Проверка Artifact
    statement = (
        select(ArtifactORM)
        .where(ArtifactORM.id == artifact_id,
               ArtifactORM.software_module_id == software_id)
    )
    res = await db.execute(statement)
    artifact = res.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail='Artifact not found or does not assigned to this software module')

    return ArtifactOut.model_validate(artifact)


@router.delete('/{software_id}/artifacts/{artifact_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_artifact_by_id(software_id: int, artifact_id: int, db:AsyncSession = Depends(get_db)):
    """Удаление Artifact (включая сам файл и метаданные) по его ID и ID Software Module"""
    # Проверка Software Module
    res = await db.execute(select(SoftwareModuleORM).where(SoftwareModuleORM.id==software_id))
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")
    if software.locked:
        raise HTTPException(status_code=409, detail="Cannot delete artifact from locked software module")

    # Проверка Artifacts
    statement = (
        select(ArtifactORM)
        .where(ArtifactORM.id==artifact_id,
               ArtifactORM.software_module_id==software_id)
    )
    res = await db.execute(statement)
    artifact = res.scalar_one_or_none()
    if not artifact:
        raise HTTPException(status_code=404, detail='Artifact not found or does not assigned to this software module')

    # Удаление из локального хранилища или S3
    storage = StorageFactory.get_storage()
    await storage.delete_file(artifact.storage_path)

    # Удаление из БД
    await db.delete(artifact)

    # Декремент количества артефактов у software module
    software.artifacts_count -= 1
    await db.commit()


@router.put('/{software_id}/software_type', response_model=SoftwareModuleOut,
            status_code=status.HTTP_200_OK)
async def assign_software_module_type(software_id: int,
                                      payload: AssignedSoftwareType,
                                      db: AsyncSession = Depends(get_db)
                                      ) -> SoftwareModuleOut:
    """Назначает тип (Software Type) на конкретный Software Module."""
    # Проверка наличия устройства и его состояния
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software Module not found")
    if software.type_id:
        raise HTTPException(status_code=409, detail="Cannot add Software Module: Software Module already has a type")

    stmt = (
        select(ActionORM)
        .join(ActionORM.distribution_set)
        .join(DistributionSetORM.software_modules)
        .where(SoftwareModuleORM.id == software_id,
               ActionORM.status.in_(
                   [ActionStatus.PENDING, ActionStatus.RUNNING, ActionStatus.WAITING_FOR_CONFIRMATION]))
    )
    res = await db.execute(stmt)
    if res.first():
        raise HTTPException(409, "Cannot change type: software module is used in active actions")

    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.id == payload.software_type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail="software Type not found")

    software.type_id = software_type.id
    software.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(software)

    return SoftwareModuleOut.model_validate(software)


@router.get('/{software_id}/software_type', response_model=SoftwareTypeOut)
async def get_assigned_software_type(software_id: int,
                                     db: AsyncSession = Depends(get_db)
                                     ) -> SoftwareTypeOut:
    """Возвращает тип (Software Module Type), назначенный на конкретный Software Module."""
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software Module not found")
    if not software.type_id:
        raise HTTPException(status_code=409, detail="Software Module does not have assigned Software Type")

    res = await db.execute(select(SoftwareTypeORM)
                           .where(SoftwareTypeORM.id == software.type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail="Software Type not found")

    return SoftwareTypeOut.model_validate(software_type)


@router.delete('/{software_id}/software_type', status_code=status.HTTP_204_NO_CONTENT)
async def unassign_software_set_type(software_id: int, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Software Type на Software Module."""
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software Module not found")
    if not software.type_id:
        raise HTTPException(status_code=409, detail="Software Module does not have assigned software Type")

    res = await db.execute(select(SoftwareTypeORM)
                           .where(SoftwareTypeORM.id == software.type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail="Software Type not found")

    software.type_id = None
    software.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(software)

