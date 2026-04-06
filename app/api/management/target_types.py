from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone

from app.schemas.target_types import TargetTypeOut, TargetTypeCreate, TargetTypeUpdate
from app.models.target_type import TargetTypeORM
from app.models.target import TargetORM
from app.db.session import get_db


router = APIRouter(tags=['Target Types'], prefix='/rest/v1/target_types')


@router.post('', response_model=TargetTypeOut, status_code=status.HTTP_201_CREATED)
async def create_target_type(payload: TargetTypeCreate, db: AsyncSession = Depends(get_db)) -> TargetTypeOut:
    """Создает тип устройства."""
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.name==payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='target type name already exists')

    target_type = TargetTypeORM(
        name=payload.name,
        description=payload.description
    )

    db.add(target_type)
    await db.commit()
    await db.refresh(target_type)

    return TargetTypeOut.model_validate(target_type)


@router.put('/{target_type_id}', response_model=TargetTypeOut, status_code=status.HTTP_200_OK)
async def update_target_type(target_type_id: int,
                             payload: TargetTypeUpdate,
                             db: AsyncSession = Depends(get_db)
                             ) -> TargetTypeOut:
    """Обновляет параметры типа устройств по его ID"""
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail='Target Type not found')

    # Проверка отсутствия дубликатов имени
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.name == payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='target type name already exists')

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(target_type, key, value)
    target_type.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(target_type)

    return TargetTypeOut.model_validate(target_type)


@router.get('', response_model=list[TargetTypeOut])
async def get_target_types(db: AsyncSession = Depends(get_db)) -> list[TargetTypeOut]:
    """Возвращает список типов устройств."""
    res = await db.execute(select(TargetTypeORM).order_by(TargetTypeORM.created_at.desc()))
    return [TargetTypeOut.model_validate(target_type) for target_type in res.scalars().all()]


@router.get('/{target_type_id}', response_model=TargetTypeOut)
async def get_target_type_by_id(target_type_id: int, db: AsyncSession = Depends(get_db)) -> TargetTypeOut:
    """Возвращает тип устройства по его id."""
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail='Target Type not found')

    return TargetTypeOut.model_validate(target_type)


@router.delete('/{target_type_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target_type(target_type_id: int, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail='Target Type not found')
    if target_type.locked:
        raise HTTPException(status_code=404, detail='Cannot delete locked Target Type')

    statement = select(TargetORM).where(TargetORM.target_type_id == target_type_id,
                                        TargetORM.deleted == False)
    result = await db.execute(statement)
    if result.first():
        raise HTTPException(409, "Cannot delete Target Type in use")

    await db.delete(target_type)
    await db.commit()


@router.delete('/{target_type_id}/locked', status_code=status.HTTP_204_NO_CONTENT)
async def unlock_target_type(target_type_id: int, db: AsyncSession = Depends(get_db)):
    """Разблокирует Target Type"""
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail='Target Type not found')

    # Проверка возможности разблокировки
    statement = select(TargetORM).where(TargetORM.target_type_id == target_type.id,
                                        TargetORM.deleted == False)
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail='Target not found')
    if target.assigned_distribution_set_id:
        raise HTTPException(
            status_code=409,
            detail="Cannot unlock: Target with such Target Type still have assigned Distribution Set"
        )

    target_type.updated_at = datetime.now(timezone.utc)
    target_type.locked = False
    await db.commit()


# @router.put('/{target_type_id}/compatible_DS_types', response_model=TargetTypeOut, status_code=status.HTTP_200_OK)


# @router.get('/{target_type_id}/compatible_DS_types', response_model=TargetTypeOut, status_code=status.HTTP_200_OK)


# @router.delete('/{target_type_id}/compatible_DS_types/{ds_type}', status_code=status.HTTP_204_NO_CONTENT)