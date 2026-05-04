import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from uuid import UUID
import math
from fastapi import HTTPException

from app.models.rollout import RolloutORM, RolloutStatus
from app.models.rollout_group import RolloutGroupORM, RolloutGroupStatus
from app.models.rollout_group_targets import rollout_group_targets
from app.models.target import TargetORM, TargetUpdateStatus
from app.models.action import ActionORM, ActionStatus, ActionType

from app.db.session import SessionLocal

from app.repositories.action import ActionRepository

from app.services.deployment_service import DeploymentValidator


async def prepare_rollout_groups(rollout_id: int):
    """
    Фоновая задача: создает группы устройств на основе заданных в Rollout параметров,
    формирует список устройств на основании RSQL-фильтра,
    добавляет связи между группами и устройствами.
    """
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
            stmt = select(TargetORM.id).where(TargetORM.controller_id.startswith(prefix),
                                              TargetORM.deleted == False)
        else:
            stmt = select(TargetORM.id).where(TargetORM.controller_id == value,
                                              TargetORM.deleted == False)
    else:
        # Неподдерживаемый фильтр – возвращаем пустой список
        return []
    result = await db.execute(stmt)
    return [row[0] for row in result.all()]


async def start_group(group_id: int) -> None:
    """
    Фоновая задача: обрабатывает группу устройств для Rollout.
    Создаёт Actions для всех целевых устройств, выполняет проверки совместимости,
    блокировки и отслеживает порог ошибок.
    """
    async with SessionLocal() as db:
        # Загрузка группы со списком устройств и связанным Rollout (включая Distribution Set)
        stmt = (
            select(RolloutGroupORM)
            .where(RolloutGroupORM.id == group_id)
            .options(
                selectinload(RolloutGroupORM.targets),
                selectinload(RolloutGroupORM.rollout).selectinload(RolloutORM.distribution_set)
            )
        )
        result = await db.execute(stmt)
        group = result.scalar_one_or_none()
        if not group or group.status != RolloutGroupStatus.READY:
            # Группа не найдена или уже запущена/завершена
            return

        rollout = group.rollout
        distribution_set = rollout.distribution_set
        action_repo = ActionRepository(db)
        validator = DeploymentValidator(db)

        total_targets = len(group.targets)
        success_count = 0
        error_count = 0
        threshold_exceeded = False   # Флаг превышения порога ошибок
        created_actions = []
        updated_targets = []
        all_affected_groups = set()

        # Обработка каждого устройство в группе
        for target in group.targets:
            try:
                # Проверка совместимости типов
                await validator.check_target_ds_compatibility(target, distribution_set)

                # Блокировка TargetType (если ещё не заблокирован)
                await validator.lock_target_side(target)

                # Отмена всех активных действий устройства (PENDING, RUNNING, WAITING_FOR_CONFIRMATION)
                affected = await action_repo.cancel_all_by_target_id(target.id)
                all_affected_groups.update(affected)

                # Обновление устройства: назначенный DS и статус
                target.assigned_distribution_set_id = distribution_set.id
                target.update_status = TargetUpdateStatus.PENDING
                target.updated_at = datetime.now(timezone.utc)
                updated_targets.append(target)

                # Создание нового Action
                action = ActionORM(
                    target_id=target.id,
                    distribution_set_id=distribution_set.id,
                    rollout_group_id=group.id,
                    status=ActionStatus.PENDING if target.auto_confirm else ActionStatus.WAITING_FOR_CONFIRMATION,
                    type=ActionType.SOFT,
                    confirmation_required=not target.auto_confirm,
                    created_at=datetime.now(timezone.utc)
                )
                db.add(action)
                created_actions.append(action)
                success_count += 1

            except HTTPException:
                error_count += 1

                # Проверка порога ошибок после каждой ошибки
                if total_targets > 0:
                    error_percent = (error_count / total_targets) * 100
                    if error_percent > rollout.error_threshold:
                        threshold_exceeded = True
                        break
                continue



        # Сохранение накопленной статистики в группу
        group.error_count = error_count

        # Итоговое вычисление процента ошибок
        error_percent = (error_count / total_targets) * 100 if total_targets > 0 else 0.0

        # Определение исхода запуска rollout_group
        is_error = False
        if total_targets == 0:
            # Пустая группа (аварийная ситуация)
            group.status = RolloutGroupStatus.FINISHED
            group.finished_at = datetime.now(timezone.utc)
        elif threshold_exceeded or success_count == 0 or error_percent > rollout.error_threshold:
            # Критическая ошибка: не создано ни одного Action, превышен порог или досрочный выход
            is_error = True
            group.status = RolloutGroupStatus.ERROR
            group.finished_at = datetime.now(timezone.utc)
            rollout.status = RolloutStatus.ERROR
            rollout.finished_at = datetime.now(timezone.utc)
        else:
            # Успешный запуск группы
            group.status = RolloutGroupStatus.RUNNING
            group.started_at = datetime.now(timezone.utc)

        # Если кампания перешла в ERROR и были созданы Actions, отменяем их
        if is_error and created_actions:
            for target in updated_targets:
                target.assigned_distribution_set_id = None
                target.update_status = TargetUpdateStatus.UNKNOWN
                target.updated_at = datetime.now(timezone.utc)
            for act in created_actions:
                act.status = ActionStatus.CANCELLED
                act.finished_at = datetime.now(timezone.utc)

        await db.commit()

        for gid in all_affected_groups:
            await enqueue_next_group_by_group_id(gid)


# async def enqueue_next_group_if_needed(target_id: uuid.UUID) -> None:
#     """Фоновая задача: проверяет группы, содержащие target, и при необходимости запускает следующую группу."""
#     async with SessionLocal() as db:
#         stmt = select(rollout_group_targets.c.rollout_group_id).where(rollout_group_targets.c.target_id == target_id)
#         group_ids = (await db.execute(stmt)).scalars().all()
#         if not group_ids:
#             return
#
#         stmt = (
#             select(RolloutGroupORM)
#             .where(RolloutGroupORM.id.in_(group_ids))
#             .options(selectinload(RolloutGroupORM.rollout).selectinload(RolloutORM.groups))
#         )
#         groups = (await db.execute(stmt)).scalars().all()
#
#         for group in groups:
#             rollout = group.rollout
#             # Если кампания уже завершена или в ошибке, дальше не обрабатываем
#             if rollout.status in (RolloutStatus.ERROR, RolloutStatus.FINISHED):
#                 break
#
#             # Обрабатываем только запущенные rollout groups
#             if group.status not in (RolloutGroupStatus.RUNNING, RolloutGroupStatus.READY):
#                 continue
#
#             total = group.total_targets
#             if total == 0:
#                 group.status = RolloutGroupStatus.FINISHED
#                 group.finished_at = datetime.now(timezone.utc)
#                 await db.commit()
#                 # Запуск следующей группы, только если кампания не в ошибке
#                 next_group = next((g for g in rollout.groups if g.group_index == group.group_index + 1), None)
#                 if next_group and next_group.status == RolloutGroupStatus.READY and rollout.status != RolloutStatus.ERROR:
#                     await start_group(next_group.id)
#                 continue
#
#             success_rate = (group.success_count / total) * 100
#             error_rate = (group.error_count / total) * 100
#             # cancelled_rate = (group.cancelled_count / total) * 100
#
#             # Если все устройства завершены
#             if group.success_count + group.error_count + group.cancelled_count == total:
#                 if error_rate > rollout.error_threshold:
#                     group.status = RolloutGroupStatus.ERROR
#                     group.finished_at = datetime.now(timezone.utc)
#                     rollout.status = RolloutStatus.ERROR
#                     rollout.finished_at = datetime.now(timezone.utc)
#                     await db.commit()
#                 elif success_rate >= rollout.success_threshold:
#                     group.status = RolloutGroupStatus.FINISHED
#                     group.finished_at = datetime.now(timezone.utc)
#                     await db.commit()
#                     next_group = next((g for g in rollout.groups if g.group_index == group.group_index + 1), None)
#                     if next_group and next_group.status == RolloutGroupStatus.READY and rollout.status != RolloutStatus.ERROR:
#                         await start_group(next_group.id)
#                 else:
#                     group.status = RolloutGroupStatus.ERROR
#                     group.finished_at = datetime.now(timezone.utc)
#                     rollout.status = RolloutStatus.ERROR
#                     rollout.finished_at = datetime.now(timezone.utc)
#                     await db.commit()
#             else:
#                 # Проверка порога ошибок даже до завершения группы
#                 if error_rate > rollout.error_threshold:
#                     group.status = RolloutGroupStatus.ERROR
#                     group.finished_at = datetime.now(timezone.utc)
#                     rollout.status = RolloutStatus.ERROR
#                     rollout.finished_at = datetime.now(timezone.utc)
#                     await db.commit()


async def enqueue_next_group_by_group_id(group_id: int) -> None:
    """
    Фоновая задача: проверяет группу по ID и при необходимости запускает следующую.
    """
    async with SessionLocal() as db:
        # Загружаем группу с rollout и его группами
        stmt = (
            select(RolloutGroupORM)
            .where(RolloutGroupORM.id == group_id)
            .options(selectinload(RolloutGroupORM.rollout).selectinload(RolloutORM.groups))
        )
        group = (await db.execute(stmt)).scalar_one_or_none()
        if not group:
            return

        # Если кампания уже завершена или в ошибке, дальше не обрабатываем
        if group.rollout.status in (RolloutStatus.ERROR, RolloutStatus.FINISHED):
            return

        # Обрабатываем только запущенные rollout groups
        if group.status not in (RolloutGroupStatus.RUNNING, RolloutGroupStatus.READY):
            return

        rollout = group.rollout
        total = group.total_targets
        if total == 0:
            # Пустая группа – завершаем и запускаем следующую
            group.status = RolloutGroupStatus.FINISHED
            group.finished_at = datetime.now(timezone.utc)
            await db.commit()
            next_group = next((g for g in rollout.groups if g.group_index == group.group_index + 1), None)
            if next_group and next_group.status == RolloutGroupStatus.READY and rollout.status != RolloutStatus.ERROR:
                await start_group(next_group.id)
            return

        success_rate = (group.success_count / total) * 100
        error_rate = (group.error_count / total) * 100
        # cancelled_rate = (group.cancelled_count / total) * 100

        # Если все устройства завершены
        if group.success_count + group.error_count + group.cancelled_count == total:
            if error_rate > rollout.error_threshold:
                group.status = RolloutGroupStatus.ERROR
                group.finished_at = datetime.now(timezone.utc)
                rollout.status = RolloutStatus.ERROR
                rollout.finished_at = datetime.now(timezone.utc)
                await db.commit()
            elif success_rate >= rollout.success_threshold:
                group.status = RolloutGroupStatus.FINISHED
                group.finished_at = datetime.now(timezone.utc)
                await db.commit()
                next_group = next((g for g in rollout.groups if g.group_index == group.group_index + 1), None)
                if next_group and next_group.status == RolloutGroupStatus.READY:
                    await start_group(next_group.id)
            else:
                group.status = RolloutGroupStatus.ERROR
                group.finished_at = datetime.now(timezone.utc)
                rollout.status = RolloutStatus.ERROR
                rollout.finished_at = datetime.now(timezone.utc)
                await db.commit()
        else:
            # Проверка порога ошибок до завершения группы
            if error_rate > rollout.error_threshold:
                group.status = RolloutGroupStatus.ERROR
                group.finished_at = datetime.now(timezone.utc)
                rollout.status = RolloutStatus.ERROR
                rollout.finished_at = datetime.now(timezone.utc)
                await db.commit()