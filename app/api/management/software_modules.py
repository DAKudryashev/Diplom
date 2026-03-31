from fastapi import APIRouter, status, HTTPException, File, UploadFile, Depends
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.schemas.software_modules import SoftwareModuleCreate, SoftwareModuleCreated, SoftwareModuleOut
from app.models.software_module import SoftwareModuleORM
from app.db.session import get_db
from app.schemas.artifacts import ArtifactOut
from app.models.artifact import ArtifactORM
from app.services.artifact_storage import StorageFactory
from app.core.config import settings


router = APIRouter(tags=['Software Modules & Artifacts'])

@router.post('/software_modules', response_model=SoftwareModuleCreated, status_code=status.HTTP_201_CREATED)
async def create_software_module(payload: SoftwareModuleCreate,
                                 db: AsyncSession = Depends(get_db)) -> SoftwareModuleCreated:
    """Создание software module"""
    software = SoftwareModuleORM(
        name=payload.name,
        version=payload.version,
        type=payload.type,
        description=payload.description
    )

    db.add(software)
    await db.commit()
    await db.refresh(software)

    return SoftwareModuleCreated.model_validate(software)


@router.get('/software_modules', response_model=list[SoftwareModuleOut])
async def get_software_modules(db: AsyncSession = Depends(get_db)) -> list[SoftwareModuleOut]:
    """Возвращение списка всех software modules в порядке создания"""
    statement = (
        select(SoftwareModuleORM)
        .order_by(SoftwareModuleORM.created_at.desc())
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    return [SoftwareModuleOut.model_validate(software) for software in res.scalars().all()]


@router.get('/software_modules/{software_id}', response_model=SoftwareModuleOut)
async def get_software_module_by_id(software_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> SoftwareModuleOut:
    """Получение software_module по ID"""
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id==software_id)
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail='software module not found')

    return SoftwareModuleOut.model_validate(software)


@router.put('/software_modules/{software_id}/set_locked', response_model=SoftwareModuleOut)
async def set_locked_software_module(software_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> SoftwareModuleOut:
    """
    Блокирует Software Module (устанавливает locked=True).
    Заблокированный модуль нельзя изменять.
    """
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id == software_id)
    )
    result = await db.execute(statement)
    software = result.scalar_one_or_none()

    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    if software.locked:
        raise HTTPException(status_code=409, detail="Software module is already locked")

    software.locked = True
    await db.commit()
    await db.refresh(software)

    return SoftwareModuleOut.model_validate(software)


@router.put('/software_modules/{software_id}/set_unlocked', response_model=SoftwareModuleOut)
async def set_unlocked_software_module(software_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> SoftwareModuleOut:
    """
    Разблокирует Software Module, если он заблокирован (устанавливает locked=False).
    Разблокированный модуль можно изменять.
    """
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id == software_id)
    )
    result = await db.execute(statement)
    software = result.scalar_one_or_none()

    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    if not software.locked:
        raise HTTPException(status_code=409, detail="Software module is already unlocked")

    software.locked = False
    await db.commit()
    await db.refresh(software)

    return SoftwareModuleOut.model_validate(software)


@router.delete('/software_modules/{software_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_software_module(software_id: str, db: AsyncSession = Depends(get_db)):
    """Удаление software_module по ID (c рекурсивным удалением назначенных Artifacts)"""
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
        .options(selectinload(SoftwareModuleORM.artifacts))
    )
    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="software module not found")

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


@router.post('/software_modules/{software_id}/artifacts',
             response_model=ArtifactOut,
             status_code=status.HTTP_201_CREATED)
async def upload_artifact(
    software_id: uuid.UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db)
) -> ArtifactOut:
    software = await db.get(SoftwareModuleORM, software_id)
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")
    if software.locked:
        raise HTTPException(status_code=409, detail="Cannot add artifact to locked software module")

    artifact_id = uuid.uuid4()
    storage = StorageFactory.get_storage()
    meta = None
    try:
        meta = await storage.save_file(file, str(artifact_id))
        artifact = ArtifactORM(
            id=artifact_id,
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
        await db.commit()
        await db.refresh(artifact)

        return ArtifactOut.model_validate(artifact)

    except Exception as e:
        if meta:
            await storage.delete_file(meta["storage_path"])
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Upload failed. Error: {e}")


@router.get('/software_modules/{software_id}/artifacts', response_model=list[ArtifactOut])
async def get_artifacts(software_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> list[ArtifactOut]:
    """
    Возвращает все Artifacts отдельного Software module
    """
    statement = (
        select(SoftwareModuleORM)
        .options(selectinload(SoftwareModuleORM.artifacts))
        .where(SoftwareModuleORM.id==software_id)
    )

    res = await db.execute(statement)
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    res = await db.execute(select(ArtifactORM).where(ArtifactORM.software_module_id==software_id))

    artifacts = res.scalars().all()

    return [ArtifactOut.model_validate(artifact) for artifact in artifacts]


@router.delete('/software_modules/{software_id}/artifacts/{artifact_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_artifact_by_id(software_id: uuid.UUID, artifact_id: uuid.UUID, db:AsyncSession = Depends(get_db)):
    """Удаление Artifact по его ID и ID Software Module"""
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

