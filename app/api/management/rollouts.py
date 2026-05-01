from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select

from app.db.session import get_db
from app.models.distribution_set import DistributionSetORM
from app.models.rollout import RolloutORM, RolloutStatus
from app.models.rollout_group import RolloutGroupORM
from app.schemas.rollouts import RolloutCreate, RolloutUpdate, RolloutCreated, RolloutOut, RolloutGroupOut
from app.tasks.rollout_tasks import prepare_rollout_groups

router = APIRouter(prefix="/rollouts", tags=["Rollouts"])


@router.post("", response_model=RolloutCreated, status_code=status.HTTP_201_CREATED)
async def create_rollout(
    payload: RolloutCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
) -> RolloutCreated:
    # Проверяем Distribution Set
    stmt = select(DistributionSetORM).where(
        DistributionSetORM.id == payload.distribution_set_id,
        DistributionSetORM.deleted == False
    )
    result = await db.execute(stmt)
    ds = result.scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Distribution set not found")
    if ds.locked:
        raise HTTPException(status_code=409, detail="Distribution set is locked, cannot create rollout")

    # Создаём объект Rollout (без подготовки групп)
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

    # Запускаем фоновую задачу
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


@router.get("/{rollout_id}/rollout_groups", response_model=list[RolloutGroupOut])
async def get_rollout_groups_by(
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