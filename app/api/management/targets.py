from fastapi import APIRouter, status, HTTPException, Depends
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, and_
from sqlalchemy.orm import selectinload

from app.schemas.targets import (TargetCreate, TargetCreated, AutoconfirmStatus, TargetAutoconfirm, AssignedDSPut,
                                 TargetUpdate, AssignedTType,
                                 TargetMetadataCreate, TargetMetadataUpdate, TargetMetadataOut)
from app.schemas.target_types import TargetTypeOut
from app.schemas.distribution_sets import DistributionSetOut
from app.schemas.actions import ActionOut, ActionStatusOut

from app.models.target import TargetORM, TargetUpdateStatus
from app.models.distribution_set import DistributionSetORM
from app.models.action import ActionORM, ActionStatus, ActionType
from app.models.target_type import TargetTypeORM
from app.models.target_metadata import TargetMetadataORM
from app.models.distribution_type import DistributionTypeORM
from app.models.target_type_compatible_ds import target_type_compatible_ds
from app.models.software_module import SoftwareModuleORM
from app.models.distribution_type_software_type import distribution_type_software_type
from app.models.software_type import SoftwareTypeORM

from app.core.security import generate_device_token, hash_token
from app.db.session import get_db


router = APIRouter(tags=['Targets'], prefix='/rest/v1/targets')


@router.post('', response_model=TargetCreated, status_code=status.HTTP_201_CREATED)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    """Создает целевое устройство (Target)."""
    # Проверка: существует ли устройство с таким controller_id
    try:
        res = await db.execute(select(TargetORM).where(TargetORM.controller_id==payload.controller_id))
        if res.scalar_one_or_none():
            raise HTTPException(status_code=409, detail='controller_id already exists')

        device_token = generate_device_token()
        # ПРОДУМАТЬ ЛОГИКУ ВЫДАЧИ ТОКЕНА
        #device_token=hash_token(device_token)

        # Создание устройства
        target = TargetORM(
            controller_id=payload.controller_id,
            name=payload.name,
            description=payload.description,
            security_token_hash=device_token
        )

        # Добавление в БД
        db.add(target)
        await db.commit()
        await db.refresh(target)

        return TargetCreated.model_validate(target)

    except Exception as e:
        raise e


@router.put('/{controller_id}', response_model=TargetCreated, status_code=status.HTTP_200_OK)
async def update_target(controller_id: str,
                        payload: TargetUpdate,
                        db: AsyncSession = Depends(get_db)
                        ) -> TargetCreated:
    """Обновляет параметры Target."""
    if payload.controller_id:
        statement = select(TargetORM).where(
            TargetORM.controller_id == payload.controller_id,
            TargetORM.deleted == False
        )
        result = await db.execute(statement)
        target = result.scalar_one_or_none()
        if target:
            raise HTTPException(status_code=409, detail="Target with such controller_id already exists")

    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    result = await db.execute(statement)
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    # Обновляем переданные not_null поля
    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(target, key, value)

    target.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(target)
    return TargetCreated.model_validate(target)


@router.get('', response_model=list[TargetCreated])
async def get_targets(db: AsyncSession = Depends(get_db)) -> list[TargetCreated]:
    """
    Возвращает список всех целевых устройств в порядке создания
    (исключая мягко удаленные).
    """
    statement = (
        select(TargetORM)
        .where(TargetORM.deleted==False)
        .options(selectinload(TargetORM.assigned_distribution_set),
                 selectinload(TargetORM.installed_distribution_set)
                 )
        .order_by(TargetORM.created_at.desc())
    )
    res = await db.execute(statement)
    return [TargetCreated.model_validate(x) for x in res.scalars().all()]


@router.get('/{controller_id}', response_model=TargetCreated)
async def get_target_by_id(controller_id: str, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    """Возвращает девайс по controller_ID."""
    statement = (
        select(TargetORM)
        .where(TargetORM.controller_id == controller_id,
               TargetORM.deleted==False
               )
        .options(selectinload(TargetORM.assigned_distribution_set),
                 selectinload(TargetORM.installed_distribution_set)
                 )
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail='Target not found')
    return TargetCreated.model_validate(target)


@router.delete('/{controller_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(controller_id: str, soft : bool = False, db: AsyncSession = Depends(get_db)):
    """
    Удаляет девайс по controller_ID (soft=true - оставит запись в БД, Actions отменяются;
    soft=false|null - полностью удалит устройство со всеми связанными Actions).
    """
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    result = await db.execute(statement)
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(404, "Target not found")

    if soft:
        # Мягкое удаление
        target.deleted = True
        target.assigned_distribution_set_id = None
        target.update_status = TargetUpdateStatus.UNKNOWN
        # Отмена активных действий
        await db.execute(
            update(ActionORM)
            .where(ActionORM.target_id == target.id,
                   ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.RUNNING]))
            .values(status=ActionStatus.CANCELLED)
        )
    else:
        # Жёсткое удаление (каскадное удаление связей)
        await db.delete(target)

    await db.commit()


@router.put('/{controller_id}/target_type', response_model=TargetCreated, status_code=status.HTTP_200_OK)
async def assign_target_type(controller_id: str,
                             payload: AssignedTType,
                             db: AsyncSession = Depends(get_db)
                             ) -> TargetCreated:
    """Назначает тип устройства (Target Type) на конкретное устройство (Target)."""
    # Проверка наличия устройства и его состояния
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    if target.target_type_id:
        raise HTTPException(status_code=409, detail="Cannot add Target Type: Target already has a type")

    # Проверка активных Actions
    statement = (
        select(ActionORM)
        .where(ActionORM.target_id == target.id,
               ActionORM.status.in_([ActionStatus.PENDING,
                                     ActionStatus.RUNNING,
                                     ActionStatus.WAITING_FOR_CONFIRMATION]))
    )
    res = await db.execute(statement)
    if res.first():
        raise HTTPException(status_code=409, detail="Cannot add Target Type to Target with Active Actions")

    # ПОТОМ СЮДА ДОБАВИТСЯ ПРОВЕРКА СОВМЕСТИМОСТИ С ТИПОМ DS, ЕСЛИ ОН УЖЕ НАЗНАЧЕН

    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == payload.target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail="Target Type not found")

    target.target_type_id = target_type.id
    target.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(target)

    return TargetCreated.model_validate(target)


@router.get('/{controller_id}/target_type', response_model=TargetTypeOut)
async def get_assigned_target_type(controller_id: str, db: AsyncSession = Depends(get_db)) -> TargetTypeOut:
    """Возвращает назначенный на конкретное устройство Target Type."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    if not target.target_type_id:
        raise HTTPException(status_code=409, detail="Target does not have assigned Target Type")

    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target.target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail="Target Type not found")

    return TargetTypeOut.model_validate(target_type)


@router.delete('/{controller_id}/target_type', status_code=status.HTTP_204_NO_CONTENT)
async def unassign_target_type(controller_id: str, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Target Type на устройство (Target)."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    if not target.target_type_id:
        raise HTTPException(status_code=409, detail="Target does not have assigned Target Type")

    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target.target_type_id))
    target_type = res.scalar_one_or_none()
    if not target_type:
        raise HTTPException(status_code=404, detail="Target Type not found")
    if target_type.locked:
        raise HTTPException(status_code=409, detail="Cannot unassign locked Target Type")

    target.target_type_id = None
    target.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(target)


@router.put('/{controller_id}/assignedDS',
             status_code=status.HTTP_200_OK,
             response_model=TargetCreated
             )
async def assign_ds_to_target(controller_id: str,
                              payload: AssignedDSPut,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetCreated:
    """Назначает Distribution Set на целевое устройство (Target).
    Distribution Set и все назначенные на него Software Modules блокируются."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    result = await db.execute(statement)
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (select(DistributionSetORM)
                 .where(DistributionSetORM.id == payload.distribution_id,
                        DistributionSetORM.deleted == False)
                 .options(selectinload(DistributionSetORM.software_modules)
                          .selectinload(SoftwareModuleORM.type),
                          selectinload(DistributionSetORM.distribution_type)
                          .selectinload(DistributionTypeORM.software_types)
                          )
                 )
    res = await db.execute(statement)
    distribution_set = res.scalar_one_or_none()
    if not distribution_set:
        raise HTTPException(status_code=404, detail="Distribution set not found")

    # Проверка повторного назначения
    if target.assigned_distribution_set_id == payload.distribution_id:
        raise HTTPException(status_code=409, detail="Distribution set already assigned to this target")

    # Проверка совместимости по типам DS и Target (если они оба есть)
    if target.target_type_id and distribution_set.distribution_type_id:
        # Проверяем совместимость через промежуточную таблицу
        stmt = select(target_type_compatible_ds).where(
            and_(
                target_type_compatible_ds.columns.target_type_id == target.target_type_id,
                target_type_compatible_ds.columns.distribution_type_id == distribution_set.distribution_type_id
            )
        )
        result = await db.execute(stmt)
        if not result.first():
            raise HTTPException(status_code=409,
                                detail=(f"Target type ID {target.target_type_id} not compatible "
                                        f"with DS type ID {distribution_set.distribution_type_id}")
                                )

    # Проверка состава DS на соответствие правилам типа (если тип задан)
    if distribution_set.distribution_type_id:
        ds_type = distribution_set.distribution_type
        # Получаем правила из связующей таблицы
        rules_stmt = (
            select(
                distribution_type_software_type.c.software_module_type_id,
                distribution_type_software_type.c.is_mandatory,
                SoftwareTypeORM.max_assignments
            )
            .join(SoftwareTypeORM,
                  SoftwareTypeORM.id == distribution_type_software_type.c.software_module_type_id)
            .where(distribution_type_software_type.c.distribution_set_type_id == ds_type.id) # type: ignore
        )
        rules_result = await db.execute(rules_stmt)
        rules = {row[0]: {"is_mandatory": row[1], "max_assignments": row[2]} for row in rules_result.all()}

        # Подсчёт количества модулей каждого типа в DS
        counts = {}
        for sm in distribution_set.software_modules:
            if sm.type_id:
                counts[sm.type_id] = counts.get(sm.type_id, 0) + 1

        # Проверка обязательных типов
        for type_id, rule in rules.items():
            if rule["is_mandatory"] and counts.get(type_id, 0) == 0:
                raise HTTPException(status_code=409, detail=(f"Missing mandatory "
                                                             f"software module type (id={type_id})"))
            if rule["max_assignments"] is not None and counts.get(type_id, 0) > rule["max_assignments"]:
                raise HTTPException(status_code=409, detail=(f"Too many modules of type"
                                                             f"{type_id}: max {rule['max_assignments']}"))

        # Проверка, что все модули имеют разрешённый тип (т.е. тип модуля есть в rules)
        for sm in distribution_set.software_modules:
            if sm.type_id and sm.type_id not in rules:
                raise HTTPException(status_code=409, detail=(f"Software module type {sm.type_id} "
                                                             f"is not allowed in this distribution set type"))

    # Отменяем все активные действия если были (PENDING, WAITING_FOR_CONFIRMATION, RUNNING)
    await db.execute(
        update(ActionORM)
        .where(
            ActionORM.target_id == target.id,
            ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.WAITING_FOR_CONFIRMATION, ActionStatus.RUNNING])
        )
        .values(status=ActionStatus.CANCELLED, finished_at=datetime.now(timezone.utc))
    )

    # Action для установки DS
    action = ActionORM(
        target_id=target.id,
        distribution_set_id=payload.distribution_id,
        status=ActionStatus.PENDING if target.auto_confirm else ActionStatus.WAITING_FOR_CONFIRMATION,
        type=ActionType.SOFT,
        confirmation_required=not target.auto_confirm,
        created_at=datetime.now(timezone.utc)
    )
    db.add(action)

    # Блокируем Distribution Set и все его Software Modules
    if not distribution_set.locked:
        distribution_set.locked = True
        distribution_set.updated_at = datetime.now(timezone.utc)
        for sw in distribution_set.software_modules:
            if not sw.locked:
                sw.updated_at = datetime.now(timezone.utc)
                sw.locked = True

    # Блокируем Target Type
    if target.target_type_id:
        res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.id == target.target_type_id))
        target_type = res.scalar_one_or_none()
        if not target_type:
            raise HTTPException(status_code=404, detail="Target Type assigned to Target not found")
        if not target_type.locked:
            target_type.locked = True
            target_type.updated_at = datetime.now(timezone.utc)

    # Блокируем Distribution Type
    if distribution_set.distribution_type_id:
        res = await db.execute(select(DistributionTypeORM)
                               .where(DistributionTypeORM.id == distribution_set.distribution_type_id))
        distribution_type = res.scalar_one_or_none()
        if not distribution_type:
            raise HTTPException(status_code=404, detail="Distribution Set Type assigned to Distribution not found")
        if not distribution_type.locked:
            distribution_type.locked = True
            distribution_type.updated_at = datetime.now(timezone.utc)

    # Обновление состояния устройства
    target.assigned_distribution_set_id = payload.distribution_id
    target.update_status = TargetUpdateStatus.PENDING
    target.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(target)

    return TargetCreated.model_validate(target)


@router.get('/{controller_id}/assignedDS', response_model=DistributionSetOut)
async def get_assigned_distribution_set(controller_id: str, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    """Возвращает Distribution Set, назначенный на конкретный Target."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    if not target.assigned_distribution_set_id:
        raise HTTPException(status_code=404, detail="There is no Distribution Set assigned to this Target")

    statement = (select(DistributionSetORM)
                 .where(DistributionSetORM.id == target.assigned_distribution_set_id,
                        DistributionSetORM.deleted == False)
                 .options(selectinload(DistributionSetORM.software_modules))
                 )
    res = await db.execute(statement)
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail="Distribution Set not found")

    return DistributionSetOut.model_validate(distribution)


@router.delete('/{controller_id}/assignedDS', status_code=status.HTTP_204_NO_CONTENT)
async def unassign_ds_from_target(controller_id: str, db: AsyncSession = Depends(get_db)):
    """Удаляет назначение Distribution Set на устройство."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    if not target.assigned_distribution_set_id:
        raise HTTPException(status_code=404, detail="There is no Distribution Set assigned to this Target")

    # Отменяем активные действия
    await db.execute(
        update(ActionORM)
        .where(ActionORM.target_id == target.id,
               ActionORM.status.in_([ActionStatus.PENDING,
                                     ActionStatus.RUNNING,
                                     ActionStatus.WAITING_FOR_CONFIRMATION]))
        .values(status=ActionStatus.CANCELLED)
    )

    target.assigned_distribution_set_id = None
    target.update_status = TargetUpdateStatus.UNKNOWN
    target.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(target)


@router.get('/{controller_id}/auto_confirm', response_model=AutoconfirmStatus)
async def get_auto_confirm(controller_id: str, db: AsyncSession = Depends(get_db)) -> AutoconfirmStatus:
    """Возвращает текущее значение AutoConfirm статуса на устройстве."""
    res = await db.execute(select(TargetORM).where(TargetORM.controller_id==controller_id,
                                                   TargetORM.deleted == False))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    return AutoconfirmStatus(auto_confirm=target.auto_confirm)


@router.patch('/{controller_id}/auto_confirm', status_code=status.HTTP_200_OK)
async def change_auto_confirm(controller_id: str,
                              patch: AutoconfirmStatus,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetAutoconfirm:
    """Обновляет значение AutoConfirm статуса на устройстве."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")
    target.auto_confirm = patch.auto_confirm
    target.updated_at = datetime.now(timezone.utc)

    # Если auto_confirm включили (стало True) - переводим все ожидающие подтверждения Action в PENDING
    if patch.auto_confirm:
        await db.execute(
            update(ActionORM)
            .where(
                ActionORM.target_id == target.id,
                ActionORM.status == ActionStatus.WAITING_FOR_CONFIRMATION
            )
            .values(
                status=ActionStatus.PENDING,
                confirmation_answered=False,
                confirmation_result=None
            )
        )

    await db.commit()
    await db.refresh(target)

    return TargetAutoconfirm(controller_id=controller_id, auto_confirm=patch.auto_confirm)


@router.get('/{controller_id}/actions', response_model=list[ActionOut])
async def get_targets_actions(controller_id: str, db: AsyncSession = Depends(get_db)) -> list[ActionOut]:
    """Возвращает всю историю Actions, вязанную с конкретным Target"""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(ActionORM)
        .where(ActionORM.target_id == target.id)
        .order_by(ActionORM.created_at.desc())
    )
    res = await db.execute(statement)

    return [ActionOut.model_validate(action) for action in res.scalars().all()]


@router.get('/{controller_id}/actions/{action_id}/status', response_model=ActionStatusOut)
async def get_targets_action_status(controller_id: str,
                                    action_id: int,
                                    db: AsyncSession = Depends(get_db)
                                    ) -> ActionStatusOut:
    """Возвращает статус конкретного Action, связанного с конкретным Target."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(ActionORM)
        .where(ActionORM.target_id == target.id, ActionORM.id == action_id)
    )
    res = await db.execute(statement)
    action = res.scalar_one_or_none()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found or do not related to this Target")

    return ActionStatusOut.model_validate({"action_status": action.status})


@router.post('/{controller_id}/metadata',
             response_model=list[TargetMetadataOut],
             status_code=status.HTTP_201_CREATED)
async def create_list_of_target_metadata(
        payload: list[TargetMetadataCreate],
        controller_id: str,
        db: AsyncSession = Depends(get_db)
) -> list[TargetMetadataOut]:
    """Создает метаданные для конкретного Target."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    # Проверка дубликатов ключей в запросе
    keys_in_payload = [m.key for m in payload]
    if len(keys_in_payload) != len(set(keys_in_payload)):
        raise HTTPException(status_code=400, detail="Duplicate keys in request")

    # Проверка существующих ключей в БД для этого Target
    statement = select(TargetMetadataORM.key).where(
        TargetMetadataORM.target_controller_id == controller_id,
        TargetMetadataORM.key.in_(keys_in_payload)
    )
    existing_result = await db.execute(statement)
    existing_keys = set(existing_result.scalars().all())
    if existing_keys:
        raise HTTPException(
            status_code=409,
            detail=f"Metadata keys already exist: {', '.join(existing_keys)}"
        )

    new_metadata = [
        TargetMetadataORM(
            target_controller_id=controller_id,
            key=meta.key,
            value=meta.value
        )
        for meta in payload
    ]
    db.add_all(new_metadata)
    await db.commit()

    for meta in new_metadata:
        await db.refresh(meta)

    return [TargetMetadataOut.model_validate(meta) for meta in new_metadata]


@router.get('/{controller_id}/metadata', response_model=list[TargetMetadataOut])
async def get_targets_metadata(controller_id: str, db: AsyncSession = Depends(get_db)) -> list[TargetMetadataOut]:
    """Возвращает все метаданные, привязанные к конкретному Target."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(TargetMetadataORM)
        .where(TargetMetadataORM.target_controller_id == target.controller_id)
    )
    res = await db.execute(statement)

    return [TargetMetadataOut.model_validate(meta) for meta in res.scalars().all()]


@router.put('/{controller_id}/metadata/{metadata_key}',
            response_model=TargetMetadataOut,
            status_code=status.HTTP_200_OK)
async def update_metadata(
        payload: TargetMetadataUpdate,
        controller_id: str,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
) -> TargetMetadataOut:
    """Обновляет значение metadata конкретного Target по key."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(TargetMetadataORM)
        .where(TargetMetadataORM.target_controller_id == target.controller_id,
               TargetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    metadata.value = payload.value
    await db.commit()
    await db.refresh(metadata)

    return TargetMetadataOut.model_validate(metadata)


@router.get('/{controller_id}/metadata/{metadata_key}', response_model=TargetMetadataOut)
async def get_single_metadata(controller_id: str,
                              metadata_key: str,
                              db: AsyncSession = Depends(get_db)
                              ) -> TargetMetadataOut:
    """Возвращает metadata c Target по key."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(TargetMetadataORM)
        .where(TargetMetadataORM.target_controller_id == target.controller_id,
               TargetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    return TargetMetadataOut.model_validate(metadata)


@router.delete('/{controller_id}/metadata/{metadata_key}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_targets_metadata(
        controller_id: str,
        metadata_key: str,
        db: AsyncSession = Depends(get_db)
):
    """Удаляет metadata с конкретного Target по key."""
    statement = select(TargetORM).where(
        TargetORM.controller_id == controller_id,
        TargetORM.deleted == False
    )
    res = await db.execute(statement)
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    statement = (
        select(TargetMetadataORM)
        .where(TargetMetadataORM.target_controller_id == target.controller_id,
               TargetMetadataORM.key == metadata_key)
    )
    res = await db.execute(statement)
    metadata = res.scalar_one_or_none()
    if not metadata:
        raise HTTPException(status_code=404, detail="Metadata not found")

    await db.delete(metadata)
    await db.commit()

