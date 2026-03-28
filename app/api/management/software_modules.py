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
from app.services.artifact_storage import ArtifactStorage


router = APIRouter(tags=['Software Modules'])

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
        .options(selectinload(SoftwareModuleORM.artifacts))
        .order_by(SoftwareModuleORM.created_at.desc())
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


@router.delete('/software_modules/{software_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_software_module(software_id: str, db: AsyncSession = Depends(get_db)):
    """Удаление software_module по controller_ID"""
    res = await db.execute(select(SoftwareModuleORM).where(SoftwareModuleORM.id==software_id))
    software = res.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="software module not found")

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
    """
    Загружает файл и привязывает его к указанному Software Module.
    """
    # Проверка существования и состояния Software Module
    statement = select(SoftwareModuleORM).where(SoftwareModuleORM.id == software_id)
    result = await db.execute(statement)
    software = result.scalar_one_or_none()

    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")
    if software.locked:
        raise HTTPException(status_code=409, detail="Cannot add artifact to locked software module")

    artifact_id = uuid.uuid4()

    # Сохранение файла и получение метаданных
    try:
        meta = await ArtifactStorage.save_file(file, str(artifact_id))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"File save error: {e}")

    # Запись в БД
    artifact = ArtifactORM(
        id=artifact_id,
        filename=meta["original_filename"],
        size=meta["size"],
        sha256=meta["sha256"],
        storage_path=meta['storage_path'],
        software_module_id=software_id,
    )
    db.add(artifact)

    software.artifacts_count += 1

    await db.commit()
    await db.refresh(artifact)

    return ArtifactOut.model_validate(artifact)


# @router.get('/software_modules/{software_id}/artifacts', response_model=list[ArtifactOut])

