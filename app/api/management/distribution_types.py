from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, delete
from datetime import datetime, timezone

from app.db.session import get_db
from app.schemas.distribution_types import (DistributionTypeCreate, DistributionTypeUpdate,
                                            DistributionTypeOut, LinkRequest, SoftwareTypeWithMandatoryOut)

from app.models.software_type import SoftwareTypeORM
from app.models.distribution_type_software_type import distribution_type_software_type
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


@router.post('/{distribution_type_id}/software_module_types', status_code=status.HTTP_200_OK)
async def add_link_software_module_types(
    distribution_type_id: int,
    payload: LinkRequest,
    db: AsyncSession = Depends(get_db)
):
    distribution_type = await db.get(DistributionTypeORM, distribution_type_id)
    if not distribution_type:
        raise HTTPException(404, "Distribution Set Type not found")

    # Загружаем все SoftwareModuleType по ID
    sm_type_ids = [link.software_module_type_id for link in payload.links]
    stmt = select(SoftwareTypeORM).where(SoftwareTypeORM.id.in_(sm_type_ids))
    result = await db.execute(stmt)
    sm_types = result.scalars().all()
    if len(sm_types) != len(sm_type_ids):
        raise HTTPException(409, "Some Software Module Types not found")

    # 3. Формируем связи
    for link in payload.links:
        # Проверяем, не существует ли уже такая связь
        stmt = select(distribution_type_software_type).where(
            and_(
                distribution_type_software_type.c.distribution_set_type_id == distribution_type_id,
                distribution_type_software_type.c.software_module_type_id == link.software_module_type_id
            )
        )
        existing = await db.execute(stmt)
        if existing.first():
            # Если существует, обновляем флаг is_mandatory
            await db.execute(
                distribution_type_software_type.update()
                .where(
                    distribution_type_software_type.c.distribution_set_type_id == distribution_type_id,
                    distribution_type_software_type.c.software_module_type_id == link.software_module_type_id
                )
                .values(is_mandatory=link.is_mandatory)
            )
        else:
            # Иначе вставляем
            await db.execute(
                distribution_type_software_type.insert().values(
                    distribution_set_type_id=distribution_type_id,
                    software_module_type_id=link.software_module_type_id,
                    is_mandatory=link.is_mandatory
                )
            )

    await db.commit()
    return {"status": "ok"}


@router.get('/{distribution_type_id}/software_module_types', response_model=list[SoftwareTypeWithMandatoryOut])
async def get_linked_software_types(distribution_type_id: int,
                                    db: AsyncSession = Depends(get_db)
                                    ) -> list[SoftwareTypeWithMandatoryOut]:
    ds_type = await db.get(DistributionTypeORM, distribution_type_id)
    if not ds_type:
        raise HTTPException(404, "Distribution set type not found")
    stmt = (
        select(
            SoftwareTypeORM,
            distribution_type_software_type.c.is_mandatory
        )
        .join(
            distribution_type_software_type,
            SoftwareTypeORM.id == distribution_type_software_type.c.software_module_type_id
        )
        .where(distribution_type_software_type.c.distribution_set_type_id == distribution_type_id) # type:ignore
    )
    result = await db.execute(stmt)
    rows = result.all()

    response = []
    for sm_type, is_mandatory in rows:
        response.append(SoftwareTypeWithMandatoryOut(
            id=sm_type.id,
            name=sm_type.name,
            description=sm_type.description,
            max_assignments=sm_type.max_assignments,
            is_mandatory=is_mandatory,
            created_at=sm_type.created_at,
            updated_at=sm_type.updated_at
        ))
    return response


@router.get('/{distribution_type_id}/software_module_types/{software_type_id}',
            response_model=SoftwareTypeWithMandatoryOut)
async def get_linked_software_type(
    distribution_type_id: int,
    software_type_id: int,
    db: AsyncSession = Depends(get_db)
):
    # Проверяем существование Distribution Set Type
    ds_type = await db.get(DistributionTypeORM, distribution_type_id)
    if not ds_type:
        raise HTTPException(status_code=404, detail="Distribution set type not found")

    # Проверяем существование Software Module Type
    sm_type = await db.get(SoftwareTypeORM, software_type_id)
    if not sm_type:
        raise HTTPException(status_code=404, detail="Software module type not found")

    # Получаем флаг is_mandatory из связующей таблицы
    stmt = select(distribution_type_software_type.c.is_mandatory).where(
        and_(
            distribution_type_software_type.c.distribution_set_type_id == distribution_type_id,
            distribution_type_software_type.c.software_module_type_id == software_type_id
        )
    )
    result = await db.execute(stmt)
    row = result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Software module type is not linked to this distribution set type")

    is_mandatory = row[0]

    return SoftwareTypeWithMandatoryOut(
        id=sm_type.id, # type:ignore
        name=sm_type.name, # type:ignore
        description=sm_type.description, # type:ignore
        max_assignments=sm_type.max_assignments, # type:ignore
        is_mandatory=is_mandatory, # type:ignore
        created_at=sm_type.created_at, # type:ignore
        updated_at=sm_type.updated_at # type:ignore
    )


@router.delete('/{distribution_type_id}/software_module_types/{software_type_id}',
               status_code=status.HTTP_204_NO_CONTENT)
async def delete_linked_software_type(
    distribution_type_id: int,
    software_type_id: int,
    db: AsyncSession = Depends(get_db)
):
    # Проверяем существование Distribution Set Type
    ds_type = await db.get(DistributionTypeORM, distribution_type_id)
    if not ds_type:
        raise HTTPException(status_code=404, detail="Distribution set type not found")

    # Проверяем существование Software Module Type
    sm_type = await db.get(SoftwareTypeORM, software_type_id)
    if not sm_type:
        raise HTTPException(status_code=404, detail="Software module type not found")

    # Удаляем запись из связующей таблицы
    stmt = delete(distribution_type_software_type).where(
        and_(
            distribution_type_software_type.c.distribution_set_type_id == distribution_type_id,
            distribution_type_software_type.c.software_module_type_id == software_type_id
        )
    )
    result = await db.execute(stmt)
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Link between these types not found")

    await db.commit()

