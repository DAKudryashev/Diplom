from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone

from app.db.session import get_db
from app.schemas.distribution_types import DistributionTypeCreate, DistributionTypeUpdate, DistributionTypeOut

from app.models.distribution_type import DistributionTypeORM
from app.models.distribution_set import DistributionSetORM

router = APIRouter(tags=['Distribution Types'], prefix='/rest/v1/distribution_types')


@router.post('', response_model=DistributionTypeOut, status_code=status.HTTP_201_CREATED)
async def create_distribution_type(payload: DistributionTypeCreate,
                                   db: AsyncSession = Depends(get_db)
                                   ) -> DistributionTypeOut:
    """Создает тип Distribution Set."""
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.name==payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='Distribution Type name already exists')

    distribution_type = DistributionTypeORM(
        name=payload.name,
        description=payload.description
    )

    db.add(distribution_type)
    await db.commit()
    await db.refresh(distribution_type)

    return DistributionTypeOut.model_validate(distribution_type)


@router.put('/{distribution_type_id}', response_model=DistributionTypeOut, status_code=status.HTTP_200_OK)
async def update_distribution_type(distribution_type_id: int,
                                   payload: DistributionTypeUpdate,
                                   db: AsyncSession = Depends(get_db)
                                   ) -> DistributionTypeOut:
    """Обновляет параметры типа Distribution Set по его ID"""
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.id == distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail='Distribution Type not found')

    # Проверка отсутствия дубликатов имени
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.name == payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='Distribution Type name already exists')

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(distribution_type, key, value)
    distribution_type.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(distribution_type)

    return DistributionTypeOut.model_validate(distribution_type)


@router.get('', response_model=list[DistributionTypeOut])
async def get_distribution_types(db: AsyncSession = Depends(get_db)) -> list[DistributionTypeOut]:
    """Возвращает список типов Distribution Set."""
    res = await db.execute(select(DistributionTypeORM).order_by(DistributionTypeORM.created_at.desc()))
    return [DistributionTypeOut.model_validate(distribution_type) for distribution_type in res.scalars().all()]


@router.get('/{distribution_type_id}', response_model=DistributionTypeOut)
async def get_distribution_type_by_id(distribution_type_id: int,
                                      db: AsyncSession = Depends(get_db)
                                      ) -> DistributionTypeOut:
    """Возвращает Distribution Type по его id."""
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.id == distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail='Distribution Type not found')

    return DistributionTypeOut.model_validate(distribution_type)


@router.delete('/{distribution_type_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_distribution_type(distribution_type_id: int, db: AsyncSession = Depends(get_db)):
    """Удаляет Distribution Set Type."""
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.id == distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail='Distribution Type not found')
    if distribution_type.locked:
        raise HTTPException(status_code=409, detail='Cannot delete locked Distribution Type')

    statement = (select(DistributionSetORM)
                 .where(DistributionSetORM.distribution_type_id == distribution_type_id,
                        DistributionSetORM.deleted == False)
                 )
    result = await db.execute(statement)
    if result.first():
        raise HTTPException(409, "Cannot delete Distribution Type in use")

    await db.delete(distribution_type)
    await db.commit()


@router.delete('/{distribution_type_id}/locked', status_code=status.HTTP_204_NO_CONTENT)
async def unlock_distribution_type(distribution_type_id: int, db: AsyncSession = Depends(get_db)):
    """Разблокирует Distribution Type"""
    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.id == distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail='Distribution Type not found')
    if not distribution_type.locked:
        raise HTTPException(status_code=409, detail='Distribution Type already unlocked')

    # Проверка возможности разблокировки
    statement = (select(DistributionSetORM)
                 .where(DistributionSetORM.distribution_type_id == distribution_type_id,
                        DistributionSetORM.deleted == False)
                 )
    res = await db.execute(statement)
    distributions = res.scalars().all()
    for distribution in distributions:
        if distribution.locked:
            raise HTTPException(
                status_code=409,
                detail="Cannot unlock: Distribution with such Type still locked"
            )

    distribution_type.updated_at = datetime.now(timezone.utc)
    distribution_type.locked = False
    await db.commit()