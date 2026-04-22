from fastapi import APIRouter, status, HTTPException, Depends
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from sqlalchemy.orm import selectinload

from app.models.software_module import SoftwareModuleORM
from app.models.target import TargetORM
from app.models.distribution_set import DistributionSetORM
from app.models.distribution_metadata import DistributionSetMetadataORM
from app.models.distribution_type import DistributionTypeORM
from app.models.action import ActionORM, ActionStatus
from app.models.distribution_type_software_type import distribution_type_software_type

from app.schemas.distribution_sets import (DistributionSetCreate, DistributionSetOut, DistributionSetUpdate,
                                           DistributionSetCreated, AssignedSMPut, DistributionMetadataCreate,
                                           DistributionMetadataUpdate, DistributionMetadataOut, AssignedDSType)
from app.schemas.distribution_types import DistributionTypeOut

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
                                  distribution_id: int,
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
async def get_distribution_by_id(distribution_id: int, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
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
async def delete_distribution_set(distribution_id: int, db: AsyncSession = Depends(get_db)):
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
async def unlock_distribution_set(distribution_id: int, db: AsyncSession = Depends(get_db)):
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


@router.put('/{distribution_id}/distribution_type', response_model=DistributionSetOut,
            status_code=status.HTTP_200_OK)
async def assign_distribution_set_type(distribution_id: int,
                                       payload: AssignedDSType,
                                       db: AsyncSession = Depends(get_db)
                                       ) -> DistributionSetOut:
    """Назначает тип (Distribution Type) на конкретный Distribution Set."""
    # Проверка наличия устройства и его состояния
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if distribution.distribution_type_id:
        raise HTTPException(status_code=409, detail="Cannot add Distribution Type: Distribution Set already has a type")

    # Проверка активных Actions
    statement = (
        select(ActionORM)
        .where(ActionORM.distribution_set_id == distribution.id,
               ActionORM.status.in_([ActionStatus.PENDING,
                                     ActionStatus.RUNNING,
                                     ActionStatus.WAITING_FOR_CONFIRMATION]))
    )
    res = await db.execute(statement)
    if res.first():
        raise HTTPException(status_code=409, detail="Cannot add Target Type to Target with Active Actions")

    # ПОТОМ СЮДА ДОБАВИТСЯ ПРОВЕРКА СОВМЕСТИМОСТИ С ТИПОМ TARGET, ЕСЛИ ОН УЖЕ НАЗНАЧЕН

    res = await db.execute(select(DistributionTypeORM).where(DistributionTypeORM.id == payload.distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail="Distribution Type not found")

    distribution.distribution_type_id = distribution_type.id
    distribution.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(distribution)

    return DistributionSetOut.model_validate(distribution)


@router.get('/{distribution_id}/distribution_type', response_model=DistributionTypeOut)
async def get_assigned_distribution_type(distribution_id: int,
                                         db: AsyncSession = Depends(get_db)
                                         ) -> DistributionTypeOut:
    """Возвращает тип (Distribution Set Type), назначенный на конкретный Distribution Set."""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if not distribution.distribution_type_id:
        raise HTTPException(status_code=409, detail="Distribution Set does not have assigned Distribution Type")

    res = await db.execute(select(DistributionTypeORM)
                           .where(DistributionTypeORM.id == distribution.distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail="Distribution Type not found")

    return DistributionTypeOut.model_validate(distribution_type)


@router.delete('/{distribution_id}/distribution_type', status_code=status.HTTP_204_NO_CONTENT)
async def unassign_distribution_set_type(distribution_id: int, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Distribution Type на Distribution Set."""
    statement = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == distribution_id,
               DistributionSetORM.deleted == False)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if not distribution.distribution_type_id:
        raise HTTPException(status_code=409, detail="Distribution Set does not have assigned Distribution Type")

    res = await db.execute(select(DistributionTypeORM)
                           .where(DistributionTypeORM.id == distribution.distribution_type_id))
    distribution_type = res.scalar_one_or_none()
    if not distribution_type:
        raise HTTPException(status_code=404, detail="Distribution Type not found")
    if distribution_type.locked:
        raise HTTPException(status_code=409, detail="Cannot unassign locked Distribution Type")

    distribution.distribution_type_id = None
    distribution.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(distribution)


@router.put('/{distribution_id}/assigned_software_modules',
             status_code=status.HTTP_200_OK, response_model=DistributionSetOut)
async def assign_software_to_distribution_set(distribution_id: int,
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
        .options(
            selectinload(DistributionSetORM.software_modules),
            selectinload(DistributionSetORM.distribution_type)
        )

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

    # Проверка совместимости типов (если оба типа определены)
    ds_type_id = distribution.distribution_type_id
    sm_type_id = software.type_id
    if ds_type_id is not None:
        # Если у DS есть тип, то у модуля должен быть тип
        if sm_type_id is None:
            raise HTTPException(status_code=409, detail=("Software module must have a type to be "
                                                         "added to a typed distribution set"))
        # Проверяем наличие связи в связующей таблице
        link_stmt = select(distribution_type_software_type).where(
            and_(
                distribution_type_software_type.c.distribution_set_type_id == ds_type_id,
                distribution_type_software_type.c.software_module_type_id == sm_type_id
            )
        )
        link_result = await db.execute(link_stmt)
        if not link_result.first():
            raise HTTPException(status_code=409, detail=("Software module type is not compatible "
                                                         "with this distribution set type"))
    # Если у DS нет типа: добавление разрешено в любом случае
    distribution.software_modules.append(software)
    distribution.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(distribution, attribute_names=["software_modules"])

    return DistributionSetOut.model_validate(distribution)


@router.delete('/{distribution_id}/assigned_software_modules/{software_id}',
               status_code=status.HTTP_204_NO_CONTENT)
async def unassign_software_to_distribution_set(distribution_id: int,
                                              software_id: int,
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


@router.post('/{distribution_id}/metadata',
             response_model=list[DistributionMetadataOut],
             status_code=status.HTTP_201_CREATED)
async def create_list_of_target_metadata(
        payload: list[DistributionMetadataCreate],
        distribution_id: int,
        db: AsyncSession = Depends(get_db)
) -> list[DistributionMetadataOut]:
    """Создает метаданные для конкретного Distribution Set."""
    statement = select(DistributionSetORM).where(
        DistributionSetORM.id == distribution_id,
        DistributionSetORM.deleted == False
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution not found")

    # Проверка дубликатов ключей в запросе
    keys_in_payload = [m.key for m in payload]
    if len(keys_in_payload) != len(set(keys_in_payload)):
        raise HTTPException(status_code=400, detail="Duplicate keys in request")

    # Проверка существующих ключей в БД для этого Distribution
    statement = select(DistributionSetMetadataORM.key).where(
        DistributionSetMetadataORM.distribution_id == distribution_id,
        DistributionSetMetadataORM.key.in_(keys_in_payload)
    )
    existing_result = await db.execute(statement)
    existing_keys = set(existing_result.scalars().all())
    if existing_keys:
        raise HTTPException(
            status_code=409,
            detail=f"Metadata keys already exist: {', '.join(existing_keys)}"
        )

    new_metadata = [
        DistributionSetMetadataORM(
            distribution_id=distribution_id,
            key=meta.key,
            value=meta.value
        )
        for meta in payload
    ]
    db.add_all(new_metadata)
    await db.commit()

    for meta in new_metadata:
        await db.refresh(meta)

    return [DistributionMetadataOut.model_validate(meta) for meta in new_metadata]


@router.get('/{distribution_id}/metadata', response_model=list[DistributionMetadataOut])
async def get_targets_metadata(distribution_id: int,
                               db: AsyncSession = Depends(get_db)
                               ) -> list[DistributionMetadataOut]:
    """Возвращает все метаданные, привязанные к конкретному Distribution Set."""
    statement = select(DistributionSetORM).where(
        DistributionSetORM.id == distribution_id,
        DistributionSetORM.deleted == False
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution not found")

    statement = (
        select(DistributionSetMetadataORM)
        .where(DistributionSetMetadataORM.distribution_id == distribution_id)
    )
    res = await db.execute(statement)

    return [DistributionMetadataOut.model_validate(meta) for meta in res.scalars().all()]


@router.put('/{distribution_id}/metadata/{metadata_key}',
            response_model=DistributionMetadataOut,
            status_code=status.HTTP_200_OK)
async def update_metadata(
        payload: DistributionMetadataUpdate,
        distribution_id: int,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
) -> DistributionMetadataOut:
    """Обновляет значение metadata конкретного Distribution Set по key."""
    statement = select(DistributionSetORM).where(
        DistributionSetORM.id == distribution_id,
        DistributionSetORM.deleted == False
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution not found")

    statement = (
        select(DistributionSetMetadataORM)
        .where(DistributionSetMetadataORM.distribution_id == distribution_id,
               DistributionSetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    metadata.value = payload.value
    await db.commit()
    await db.refresh(metadata)

    return DistributionMetadataOut.model_validate(metadata)


@router.get('/{distribution_id}/metadata/{metadata_key}', response_model=DistributionMetadataOut)
async def get_single_metadata(distribution_id: int,
                              metadata_key: str,
                              db: AsyncSession = Depends(get_db)
                              ) -> DistributionMetadataOut:
    """Возвращает metadata c Distribution Set по key."""
    statement = select(DistributionSetORM).where(
        DistributionSetORM.id == distribution_id,
        DistributionSetORM.deleted == False
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution not found")

    statement = (
        select(DistributionSetMetadataORM)
        .where(DistributionSetMetadataORM.distribution_id == distribution_id,
               DistributionSetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    return DistributionMetadataOut.model_validate(metadata)


@router.delete('/{distribution_id}/metadata/{metadata_key}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_targets_metadata(
        distribution_id: int,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
):
    """Удаляет metadata с конкретного Distribution Set по key."""
    statement = select(DistributionSetORM).where(
        DistributionSetORM.id == distribution_id,
        DistributionSetORM.deleted == False
    )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution not found")

    statement = (
        select(DistributionSetMetadataORM)
        .where(DistributionSetMetadataORM.distribution_id == distribution_id,
               DistributionSetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    await db.delete(metadata)
    await db.commit()
