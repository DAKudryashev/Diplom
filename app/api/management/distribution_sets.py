from fastapi import APIRouter, status, HTTPException, Response, File, UploadFile, Depends
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.software_module import SoftwareModuleORM, SoftwareModuleType
from app.schemas.distribution_sets import DistributionSetCreate, DistributionSetOut, DistributionSetCreated
from app.models.distribution_set import DistributionSetORM
from app.db.session import get_db


router = APIRouter(tags=['Distributions'])


@router.post('/distributions', response_model=DistributionSetCreated, status_code=status.HTTP_201_CREATED)
async def create_distribution(payload: DistributionSetCreate,
                              db: AsyncSession = Depends(get_db)) -> DistributionSetCreated:

    distribution = DistributionSetORM(
        name=payload.name,
        version=payload.version,
        description=payload.description
    )

    db.add(distribution)
    await db.commit()
    await db.refresh(distribution)

    return DistributionSetCreated.model_validate(distribution)


@router.get('/distributions', response_model=list[DistributionSetOut])
async def get_distributions(db: AsyncSession = Depends(get_db)) -> list[DistributionSetOut]:
    statement = (
        select(DistributionSetORM)
        .order_by(DistributionSetORM.created_at.desc())
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    return [DistributionSetOut.model_validate(distribution) for distribution in res.scalars().all()]


@router.get('/distributions/{distribution_id}', response_model=DistributionSetOut)
async def get_distribution_by_id(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')
    return DistributionSetOut.model_validate(distribution)


@router.delete('/distributions/{distribution_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')

    await db.delete(distribution)
    await db.commit()


@router.post('/distributions/{distribution_id}/assign_software/{software_id}',
             status_code=status.HTTP_201_CREATED, response_model=DistributionSetOut)
async def assign_software_to_distribution_set(distribution_id: uuid.UUID,
                                              software_id: uuid.UUID,
                                              db: AsyncSession = Depends(get_db)
                                              ) -> DistributionSetOut:
    """
    Назначает существующий Software Module к Distribution Set.
    """
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id)
        .options(selectinload(DistributionSetORM.software_modules))

    )

    result = await db.execute(statement)
    distribution = result.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")

    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == software_id)
    )

    result = await db.execute(statement)
    software = result.scalar_one_or_none()
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    if software in distribution.software_modules:
        raise HTTPException(status_code=409, detail="Software module already assigned to this distribution set")

    # Проверка: если модуль типа FIRMWARE, убедиться, что в Distribution Set нет другого firmware
    if software.type == SoftwareModuleType.FIRMWARE:
        existing_firmware = any(m.type == SoftwareModuleType.FIRMWARE for m in distribution.software_modules)
        if existing_firmware:
            raise HTTPException(status_code=409, detail="Distribution set already contains a firmware module")

    distribution.software_modules.append(software)
    distribution.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(distribution, attribute_names=["software_modules"])  # обновить коллекцию

    return DistributionSetOut.model_validate(distribution)


@router.delete('/distributions/{distribution_id}/assign_software/{software_id}',
               status_code=status.HTTP_204_NO_CONTENT)
async def unassign_software_to_distribution_set(distribution_id: uuid.UUID,
                                              software_id: uuid.UUID,
                                              db: AsyncSession = Depends(get_db)):
    """
    Удаляет назначение Software Module к Distribution Set.
    """
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    result = await db.execute(statement)
    distribution = result.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")

    software = await db.get(SoftwareModuleORM, software_id)
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    if software not in distribution.software_modules:
        raise HTTPException(status_code=404, detail="Software module not assigned to this distribution set")

    distribution.software_modules.remove(software)
    distribution.updated_at = datetime.now(timezone.utc)
    await db.commit()