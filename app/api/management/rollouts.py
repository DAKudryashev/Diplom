from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select, exists

from app.db.session import get_db

from app.models.distribution_set import DistributionSetORM
from app.models.rollout import RolloutORM, RolloutStatus
from app.models.rollout_group import RolloutGroupORM, RolloutGroupStatus

from app.schemas.rollouts import RolloutCreate, RolloutUpdate, RolloutCreated, RolloutOut, RolloutGroupOut
from app.schemas.targets import TargetCreated

from app.tasks.rollout_tasks import prepare_rollout_groups, start_group, enqueue_next_group_by_group_id

from app.services.deployment_service import DeploymentValidator


router = APIRouter(prefix="/rollouts", tags=["Rollouts"])


@router.post("", response_model=RolloutCreated, status_code=status.HTTP_201_CREATED)
async def create_rollout(
    payload: RolloutCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
) -> RolloutCreated:
    # Дубликаты имени Rollout
    stmt = (
        exists(RolloutORM)
        .where(RolloutORM.name == payload.name)
    )
    res = await db.execute(select(stmt))
    exists_flag = res.scalar()
    if exists_flag:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rollout name already exists"
        )

    # Проверяем Distribution Set
    stmt = (
        select(DistributionSetORM)
        .where(
        DistributionSetORM.id == payload.distribution_set_id,
        DistributionSetORM.deleted == False
        )
        .options(
            selectinload(DistributionSetORM.software_modules),
            selectinload(DistributionSetORM.distribution_type)
        )
    )
    result = await db.execute(stmt)
    ds = result.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if ds.locked:
        raise HTTPException(status_code=409, detail="Distribution set is locked, cannot create rollout")

    # Валидация состава DS (обязательные модули, max_assignments)
    validator = DeploymentValidator(db)
    await validator.validate_distribution_set_rules(ds)

    # Блокировка DS, его Software Modules и Distribution Type
    await validator.lock_distribution_side(ds)

    # Создание объекта Rollout (без подготовки групп)
    rollout = RolloutORM(
        name=payload.name,
        description=payload.description,
        distribution_set_id=payload.distribution_set_id,
        target_filter_query=payload.target_filter_query,
        amount_groups=payload.amount_groups,
        group_size = payload.group_size,
        success_threshold=payload.success_threshold,
        error_threshold=payload.error_threshold,
        status=RolloutStatus.CREATING
    )
    db.add(rollout)
    await db.commit()
    await db.refresh(rollout)

    # Запускаем фоновую задачу на подготовку групп
    background_tasks.add_task(prepare_rollout_groups, rollout.id)

    return RolloutCreated.model_validate(rollout)


@router.put("/{rollout_id}", response_model=RolloutCreated)
async def update_rollout(
    rollout_id: int,
    payload: RolloutUpdate,
    db: AsyncSession = Depends(get_db)
) -> RolloutCreated:
    stmt = (
        select(RolloutORM)
        .where(
            RolloutORM.id == rollout_id
        )
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(404, "Rollout not found")

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(payload, key, value)
    rollout.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(rollout)
    return RolloutCreated.model_validate(rollout)


@router.get("", response_model=list[RolloutOut])
async def get_rollouts(db: AsyncSession = Depends(get_db)) -> list[RolloutOut]:
    stmt = (
        select(RolloutORM)
        .options(
            selectinload(RolloutORM.groups)
        )
        .order_by(
            RolloutORM.created_at.desc()
        )
    )

    result = await db.execute(stmt)
    rollouts = result.scalars().all()
    return [RolloutOut.model_validate(rollout) for rollout in rollouts]


@router.get("/{rollout_id}", response_model=RolloutOut)
async def get_rollout(
    rollout_id: int,
    db: AsyncSession = Depends(get_db)
) -> RolloutOut:
    stmt = (
        select(RolloutORM)
        .where(
            RolloutORM.id == rollout_id
        )
        .options(
            selectinload(RolloutORM.groups)
        )
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(404, "Rollout not found")

    return RolloutOut.model_validate(rollout)


@router.delete("/{rollout_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rollout(
    rollout_id: int,
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(RolloutORM)
        .where(
            RolloutORM.id == rollout_id
        )
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(404, "Rollout not found")

    await db.delete(rollout)
    await db.commit()


@router.post("/{rollout_id}/start", response_model=RolloutOut)
async def start_rollout(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
) -> RolloutOut:
    # Загружаем Rollout вместе с группами (нужна первая группа)
    stmt = (
        select(RolloutORM)
        .where(RolloutORM.id == rollout_id)
        .options(selectinload(RolloutORM.groups))
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(404, "Rollout not found")
    if rollout.status != RolloutStatus.READY:
        raise HTTPException(409, f"Rollout is not ready (status: {rollout.status})")

    # Находим первую группу (индекс 0)
    first_group = next((g for g in rollout.groups if g.group_index == 0), None)
    if not first_group:
        raise HTTPException(409, "Rollout has no groups (prepare still running?)")

    # Переводим кампанию в статус RUNNING
    rollout.status = RolloutStatus.RUNNING
    rollout.started_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(rollout)

    # Запускаем первую группу (создаём Actions)
    background_tasks.add_task(start_group, first_group.id)

    return RolloutOut.model_validate(rollout)


@router.post("/{rollout_id}/pause", response_model=RolloutOut)
async def pause_rollout(rollout_id: int, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(RolloutORM)
        .where(RolloutORM.id == rollout_id)
        .options(selectinload(RolloutORM.groups))
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(status_code=404, detail="Rollout not found")
    if rollout.status != RolloutStatus.RUNNING:
        raise HTTPException(status_code=409, detail="Rollout can be paused only when it's RUNNING")
    rollout.status = RolloutStatus.PAUSED
    await db.commit()
    await db.refresh(rollout)
    return rollout


@router.post("/{rollout_id}/resume", response_model=RolloutOut)
async def resume_rollout(
        rollout_id: int,
        background_tasks: BackgroundTasks,
        db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(RolloutORM)
        .where(RolloutORM.id == rollout_id)
        .options(selectinload(RolloutORM.groups))
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(status_code=404, detail="Rollout not found")
    if rollout.status != RolloutStatus.PAUSED:
        raise HTTPException(status_code=409, detail="Rollout can be resumed only when it's PAUSED")

    rollout.status = RolloutStatus.RUNNING
    await db.commit()
    await db.refresh(rollout)

    # После возобновления проверяем все незавершённые группы, чтобы при необходимости запустить следующую
    stmt = select(RolloutGroupORM).where(
        RolloutGroupORM.rollout_id == rollout_id,
        RolloutGroupORM.status.in_([RolloutGroupStatus.READY, RolloutGroupStatus.RUNNING])
    )
    result = await db.execute(stmt)
    groups = result.scalars().all()
    for group in groups:
        background_tasks.add_task(enqueue_next_group_by_group_id, group.id)

    return rollout


@router.post("/{rollout_id}/trigger_next_group", response_model=RolloutOut)
async def trigger_next_group(
    rollout_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    # Загружаем rollout с группами
    stmt = (
        select(RolloutORM)
        .where(RolloutORM.id == rollout_id)
        .options(selectinload(RolloutORM.groups))
    )
    result = await db.execute(stmt)
    rollout = result.scalar_one_or_none()
    if not rollout:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rollout not found")
    if rollout.status != RolloutStatus.RUNNING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Rollout is not RUNNING")

    # Найти READY группу с минимальным индексом
    ready_groups = [g for g in rollout.groups if g.status == RolloutGroupStatus.READY]
    if not ready_groups:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "No ready group found (maybe all groups are already finished or running)")
    next_group = min(ready_groups, key=lambda g: g.group_index)

    # Запускаем эту группу в фоне
    background_tasks.add_task(start_group, next_group.id)
    return rollout


@router.get("/{rollout_id}/rollout_groups", response_model=list[RolloutGroupOut])
async def get_rollout_groups_by_rollout_id(
    rollout_id: int,
    db: AsyncSession = Depends(get_db)
) -> list[RolloutGroupOut]:
    stmt = (
        select(RolloutGroupORM)
        .where(
            RolloutGroupORM.rollout_id == rollout_id
        )
        .order_by(
            RolloutGroupORM.name
        )
    )

    result = await db.execute(stmt)
    rollout_groups = result.scalars().all()
    return [RolloutGroupOut.model_validate(rollout_group) for rollout_group in rollout_groups]


@router.get("/{rollout_id}/rollout_groups/{group_id}/targets", response_model=list[TargetCreated])
async def get_targets_form_rollout_group(
    rollout_id: int,
    group_id: int,
    db: AsyncSession = Depends(get_db)
) -> list[TargetCreated]:
    """Возвращает список устройств, назначенных в конкретную группу."""
    rollout = await db.get(RolloutORM, rollout_id)
    if not rollout:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rollout not found"
        )

    stmt = (
        select(RolloutGroupORM)
        .where(
            RolloutGroupORM.rollout_id == rollout_id,
            RolloutGroupORM.id == group_id
        )
        .options(
            selectinload(RolloutGroupORM.targets)
        )
    )

    res = await db.execute(stmt)
    group = res.scalar_one_or_none()
    if not group:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rollout Group not found"
        )

    return [TargetCreated.model_validate(target) for target in group.targets]