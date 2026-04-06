from fastapi import APIRouter, status, HTTPException, Depends
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.software_module import SoftwareModuleORM, SoftwareModuleType
from app.models.target import TargetORM
from app.schemas.distribution_sets import (DistributionSetCreate, DistributionSetOut, DistributionSetUpdate,
                                           DistributionSetCreated, AssignedSMPut)
from app.models.distribution_set import DistributionSetORM
from app.db.session import get_db


router = APIRouter(tags=['Distributions'], prefix='/rest/v1/distributions')


@router.post('', response_model=DistributionSetCreated, status_code=status.HTTP_201_CREATED)
async def create_distribution(payload: DistributionSetCreate,
                              db: AsyncSession = Depends(get_db)) -> DistributionSetCreated:
    """Создает Distribution Set"""
    distribution = DistributionSetORM(
        name=payload.name,
        version=payload.version,
        description=payload.description
    )

    db.add(distribution)
    await db.commit()
    await db.refresh(distribution)

    return DistributionSetCreated.model_validate(distribution)


@router.put('/{distribution_id}', response_model=DistributionSetOut, status_code=status.HTTP_200_OK)
async def update_distribution_set(payload: DistributionSetUpdate,
                                  distribution_id: uuid.UUID,
                                  db: AsyncSession = Depends(get_db)
                                  ) -> DistributionSetOut:
    """Обновляет параметры Distribution Set"""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
              DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(distribution, key, value)
    distribution.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(distribution)

    return DistributionSetOut.model_validate(distribution)


@router.get('', response_model=list[DistributionSetOut])
async def get_distributions(db: AsyncSession = Depends(get_db)) -> list[DistributionSetOut]:
    """Возвращает список всех Distribution Set (кроме мягко удаленных)"""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.deleted==False)
        .order_by(DistributionSetORM.created_at.desc())
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    return [DistributionSetOut.model_validate(distribution) for distribution in res.scalars().all()]


@router.get('/{distribution_id}', response_model=DistributionSetOut)
async def get_distribution_by_id(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    """Возвращает Distribution Set по его ID"""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')
    return DistributionSetOut.model_validate(distribution)


@router.delete('/{distribution_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_distribution_set(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Удаляет Distribution Set (доступно только мягкое удаление для сохранения истории Actions)"""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')
    if distribution.locked:
        raise HTTPException(status_code=409,
                            detail='Cannot delete locked Distribution Set. It may have Actions uncompleted')

    distribution.deleted = True
    await db.commit()


@router.delete('/{distribution_id}/locked', status_code=status.HTTP_204_NO_CONTENT)
async def unlock_distribution_set(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Разблокирует Distribution Set (удаляет блокировку).
    Разблокировка возможна только если Distribution Set не назначен ни на одно целевое устройство."""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if not distribution.locked:
        raise HTTPException(status_code=409, detail="Distribution set is not locked")

    statement = select(TargetORM).where(TargetORM.assigned_distribution_set_id == distribution_id)
    result = await db.execute(statement)
    if result.first():
        raise HTTPException(
            status_code=409,
            detail="Cannot unlock: Distribution Set is still assigned to some Targets"
        )

    distribution.updated_at = datetime.now(timezone.utc)
    distribution.locked = False
    await db.commit()


@router.put('/{distribution_id}/assigned_software_modules',
             status_code=status.HTTP_200_OK, response_model=DistributionSetOut)
async def assign_software_to_distribution_set(distribution_id: uuid.UUID,
                                              payload: AssignedSMPut,
                                              db: AsyncSession = Depends(get_db)
                                              ) -> DistributionSetOut:
    """
    Назначает существующий Software Module на Distribution Set.
    """
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))

    )
    result = await db.execute(statement)
    distribution = result.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")

    if distribution.locked:
        raise HTTPException(status_code=409, detail=("Cannot add Software Modules to locked Distribution Sets. "
                                                    "It may have active Actions")
                            )
    statement = (
        select(SoftwareModuleORM)
        .where(SoftwareModuleORM.id == payload.software_module_id)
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
    await db.refresh(distribution, attribute_names=["software_modules"])

    return DistributionSetOut.model_validate(distribution)


@router.delete('/{distribution_id}/assigned_software_modules/{software_id}',
               status_code=status.HTTP_204_NO_CONTENT)
async def unassign_software_to_distribution_set(distribution_id: uuid.UUID,
                                              software_id: uuid.UUID,
                                              db: AsyncSession = Depends(get_db)):
    """
    Удаляет назначение Software Module к Distribution Set.
    """
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    result = await db.execute(statement)
    distribution = result.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if distribution.locked:
        raise HTTPException(status_code=409, detail=("Cannot delete Software Modules from locked Distribution Sets. "
                                                     "It may have active Actions")
                            )

    software = await db.get(SoftwareModuleORM, software_id)
    if not software:
        raise HTTPException(status_code=404, detail="Software module not found")

    if software not in distribution.software_modules:
        raise HTTPException(status_code=404, detail="Software module is not assigned to this distribution set")

    distribution.software_modules.remove(software)
    distribution.updated_at = datetime.now(timezone.utc)
    await db.commit()