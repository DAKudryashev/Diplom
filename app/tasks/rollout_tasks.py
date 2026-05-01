from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from uuid import UUID
import math

from app.db.session import SessionLocal
from app.models.rollout import RolloutORM, RolloutStatus
from app.models.rollout_group import RolloutGroupORM, RolloutGroupStatus
from app.models.rollout_group_targets import rollout_group_targets
from app.models.target import TargetORM

async def prepare_rollout_groups(rollout_id: int):
    async with SessionLocal() as db:

        rollout = await db.get(RolloutORM, rollout_id)
        if not rollout:
            return

        target_ids = await _evaluate_filter(rollout.target_filter_query, db)
        total = len(target_ids)
        if total == 0:
            rollout.status = RolloutStatus.ERROR
            await db.commit()
            return

        # Определяем параметры группировки
        if rollout.group_size is not None and rollout.group_size > 0:
            # Группировка по фиксированному размеру
            size = rollout.group_size
            amount = math.ceil(total / size)
            groups = []
            for i in range(amount):
                start = i * size
                end = min(start + size, total)
                group_targets = target_ids[start:end]
                groups.append((f"Group {i+1} of {amount}", i, group_targets))
        else:
            # Группировка по фиксированному количеству групп
            amount = rollout.amount_groups
            base_size = total // amount
            remainder = total % amount
            groups = []
            start = 0
            for i in range(amount):
                sz = base_size + (1 if i < remainder else 0)
                group_targets = target_ids[start:start+sz]
                start += sz
                groups.append((f"Group {i+1} of {amount}", i, group_targets))

        # Создаём группы и связи
        for name, idx, target_id_list in groups:
            group = RolloutGroupORM(
                rollout_id=rollout_id,
                name=name,
                group_index=idx,
                status=RolloutGroupStatus.READY,
                total_targets=len(target_id_list)
            )
            db.add(group)
            await db.flush()
            for tid in target_id_list:
                await db.execute(
                    rollout_group_targets.insert().values(
                        rollout_group_id=group.id,
                        target_id=tid
                    )
                )

        rollout.total_targets = total
        rollout.total_groups = amount
        rollout.status = RolloutStatus.READY
        await db.commit()


async def _evaluate_filter(filter_query: str, db: AsyncSession) -> list[UUID]:
    """
    Вспомогательная функция: преобразует RSQL-фильтр в список UUID target.id.
    Упрощённая версия – поддерживает только 'controller_id==*' и 'controller_id==value' / 'controller_id==value*'.
    """
    query = filter_query.strip()
    if query == "controller_id==*":
        stmt = select(TargetORM.id).where(TargetORM.deleted == False)
    elif query.startswith("controller_id=="):
        value = query.split("==")[1]
        if value.endswith("*"):
            prefix = value[:-1]
            stmt = select(TargetORM.id).where(TargetORM.controller_id.startswith(prefix), TargetORM.deleted == False)
        else:
            stmt = select(TargetORM.id).where(TargetORM.controller_id == value, TargetORM.deleted == False)
    else:
        # Неподдерживаемый фильтр – возвращаем пустой список
        return []
    result = await db.execute(stmt)
    return [row[0] for row in result.all()]