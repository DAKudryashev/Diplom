from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone

from app.schemas.target_types import TargetTypeOut, TargetTypeCreate, TargetTypeUpdate, CompatibleDSTypes
from app.schemas.distribution_types import DistributionTypeOut
from app.models.target_type import TargetTypeORM
from app.models.target import TargetORM
from app.models.distribution_type import DistributionTypeORM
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
        raise HTTPException(status_code=409, detail='Cannot delete locked Target Type')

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
    if not target_type.locked:
        raise HTTPException(status_code=409, detail='Target type already unlocked')
    # Проверка возможности разблокировки
    statement = select(TargetORM).where(TargetORM.target_type_id == target_type.id,
                                        TargetORM.deleted == False)
    res = await db.execute(statement)
    targets = res.scalars().all()
    for target in targets:
        if target.assigned_distribution_set_id:
            raise HTTPException(
                status_code=409,
                detail="Cannot unlock: Target with such Target Type still have assigned Distribution Set"
            )

    target_type.updated_at = datetime.now(timezone.utc)
    target_type.locked = False
    await db.commit()


@router.post('/{target_type_id}/compatible_DS_types', response_model=list[DistributionTypeOut],
             status_code=status.HTTP_201_CREATED)
async def add_compatible_distribution_set_types(
    target_type_id: int,
    payload: CompatibleDSTypes,
    db: AsyncSession = Depends(get_db)
) -> list[DistributionTypeOut]:
    statement = (
        select(TargetTypeORM)
        .where(TargetTypeORM.id == target_type_id)
        .options(selectinload(TargetTypeORM.compatible_distribution_types))
    )
    res = await db.execute(statement)
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(404, "Target type not found")

    # Загружаем все указанные типы дистрибутивов
    stmt = select(DistributionTypeORM).where(DistributionTypeORM.id.in_(payload.type_ids))
    result = await db.execute(stmt)
    ds_types = result.scalars().all()

    # Проверяем, что все ID существуют
    if len(ds_types) != len(payload.type_ids):
        raise HTTPException(409, "Some distribution set types not found")

    # Фильтруем те, которых ещё нет в списке
    existing_ids = {ds.id for ds in target_type.compatible_distribution_types}
    new_ds_types = [ds for ds in ds_types if ds.id not in existing_ids]

    # Добавляем новые связи
    target_type.compatible_distribution_types.extend(new_ds_types)
    await db.commit()
    await db.refresh(target_type, attribute_names=["compatible_distribution_types"])

    # Возвращаем все текущие совместимые типы
    return [DistributionTypeOut.model_validate(t) for t in target_type.compatible_distribution_types]


@router.get('/{target_type_id}/compatible_DS_types', response_model=list[DistributionTypeOut])
async def get_compatible_distribution_set_types(
    target_type_id: int,
    db: AsyncSession = Depends(get_db)
) -> list[DistributionTypeOut]:
    statement = (
        select(TargetTypeORM)
        .where(TargetTypeORM.id==target_type_id)
        .options(selectinload(TargetTypeORM.compatible_distribution_types))
    )
    res = await db.execute(statement)
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(404, "Target Type not found")

    return [DistributionTypeOut.model_validate(t) for t in target_type.compatible_distribution_types]


@router.delete('/{target_type_id}/compatible_DS_types/{ds_type_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_compatible_distribution_set_type(
    target_type_id: int,
    ds_type_id: int,
    db: AsyncSession = Depends(get_db)
):
    statement = (
        select(TargetTypeORM)
        .where(TargetTypeORM.id == target_type_id)
        .options(selectinload(TargetTypeORM.compatible_distribution_types))
    )
    res = await db.execute(statement)
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail="Target Type not found")

    ds_type = await db.get(DistributionTypeORM, ds_type_id)
    if not ds_type:
        raise HTTPException(status_code=404, detail="Distribution Set Type not found")

    # Проверка связи
    if ds_type not in target_type.compatible_distribution_types:
        raise HTTPException(status_code=404, detail="Compatibility relationship not found")

    target_type.compatible_distribution_types.remove(ds_type)
    await db.commit()