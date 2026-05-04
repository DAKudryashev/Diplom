from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, exists, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.action import ActionORM, ActionStatus
from app.models.distribution_set import DistributionSetORM
from app.models.software_module import SoftwareModuleORM


class ActionRepository:
    """Repository для работы с ActionORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, action_id: int) -> ActionORM | None:
        """
        Простое получение Action без связей.
        """
        return await self.db.get(ActionORM, action_id)


    async def get_all(self) -> list[ActionORM]:
        """
        Возвращает список всех ActionOrm в порядке создания
        """
        stmt = (
            select(ActionORM)
            .order_by(
                ActionORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_all_by_target_id(self, target_id: uuid.UUID) -> list[ActionORM]:

        stmt = (
            select(ActionORM)
            .where(
                ActionORM.target_id == target_id
            )
            .order_by(
                ActionORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_by_id_and_target_id(
            self,
            action_id: int,
            target_id: uuid.UUID
    ) -> ActionORM | None:

        stmt = (
            select(ActionORM)
            .where(
                ActionORM.id == action_id,
                ActionORM.target_id == target_id
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_next_for_controller(self, target_id: uuid.UUID) -> ActionORM | None:
        """
        Следующее действие для устройства в ddi.
        Action + Distribution + Software + Software Type + Artifacts
        Приоритет:
        1. WAITING_FOR_CONFIRMATION
        2. PENDING
        """

        stmt = (
            select(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.status.in_([
                    ActionStatus.PENDING,
                    ActionStatus.WAITING_FOR_CONFIRMATION,
                ])
            )
            .order_by(
                ActionORM.status.desc(),  # WAITING_FOR_CONFIRMATION выше
                ActionORM.weight.asc(),
                ActionORM.created_at.asc(),
            )
            .limit(1)
            .options(
                selectinload(ActionORM.distribution_set)
                .selectinload(DistributionSetORM.software_modules)
                .selectinload(SoftwareModuleORM.artifacts),

                selectinload(ActionORM.distribution_set)
                .selectinload(DistributionSetORM.software_modules)
                .selectinload(SoftwareModuleORM.type),
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_action_details_by_id(self, action_id: int) -> ActionORM | None:
        """
        Action + Distribution + Software + Software Type + Artifacts
        """

        stmt = (
            select(ActionORM)
            .where(ActionORM.id == action_id)
            .options(
                selectinload(ActionORM.distribution_set)
                .selectinload(DistributionSetORM.software_modules)
                .selectinload(SoftwareModuleORM.artifacts),

                selectinload(ActionORM.distribution_set)
                .selectinload(DistributionSetORM.software_modules)
                .selectinload(SoftwareModuleORM.type),
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_active_for_controller(self, target_id: uuid.UUID, distribution_id: int) -> ActionORM | None:
        """
        Активные действия устройства (RUNNING + PENDING)
        """

        stmt = (
            select(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.distribution_set_id == distribution_id,
                ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.RUNNING])
            )
            .limit(1)
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_first_active_by_distribution(
            self,
            ds_id: int
    ) -> list[ActionORM]:

        stmt = (
            select(ActionORM)
            .where(
                ActionORM.distribution_set_id == ds_id,
                ActionORM.status.in_(
                    [ActionStatus.PENDING,
                     ActionStatus.RUNNING,
                     ActionStatus.WAITING_FOR_CONFIRMATION]
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def is_active_exists_with_software_module(self, software_id: int) -> bool:
        """
        Возвращает флаг наличия активного Action с указанным Software.
        """

        stmt = (
            exists(ActionORM)
            .where(
                ActionORM.status.in_(
                    [ActionStatus.PENDING,
                     ActionStatus.RUNNING,
                     ActionStatus.WAITING_FOR_CONFIRMATION]
                ),
                ActionORM.distribution_set.has(
                    DistributionSetORM.software_modules.any(SoftwareModuleORM.id == software_id)
                )
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def is_active_exists_by_target_id(self, target_id: uuid.UUID) -> bool:
        """Проверка активных действий для конкретного Target"""

        stmt = (
            exists(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.status.in_(
                    [ActionStatus.PENDING,
                     ActionStatus.RUNNING,
                     ActionStatus.WAITING_FOR_CONFIRMATION]
                )
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def cancel_all_by_target_id(self, target_id: uuid.UUID) -> set[int]:
        """
        Отмена всех активных действий у Target + при необходимости обновление статистики по Rollout.
        Возвращает set с ID затронутых rollout_groups.
        """
        # Получаем активные действия, привязанные к rollout группам
        stmt = (
            select(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.status.in_(
                    [ActionStatus.PENDING,
                     ActionStatus.RUNNING,
                     ActionStatus.WAITING_FOR_CONFIRMATION]
                ),
                ActionORM.rollout_group_id.isnot(None)
            )
            .options(
                selectinload(ActionORM.rollout_group)
            )
        )
        result = await self.db.execute(stmt)
        actions = result.scalars().all()
        group_ids = set()
        # Для каждого действия увеличиваем cancelled_count соответствующей группы
        for action in actions:
            group = action.rollout_group
            if group:
                group.cancelled_count += 1
                group_ids.add(group.id)

        await self.db.execute(
            update(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.status.in_(
                    [ActionStatus.PENDING,
                     ActionStatus.RUNNING,
                     ActionStatus.WAITING_FOR_CONFIRMATION]
                )
            )
            .values(
                status=ActionStatus.CANCELLED,
                finished_at=datetime.now(timezone.utc)
            )
        )

        return group_ids


    async def confirm_by_target_id(self, target_id: uuid.UUID) -> None:
        """
        Сброс WAITING_FOR_CONFIRMATION обратно в PENDING
        """

        await self.db.execute(
            update(ActionORM)
            .where(
                ActionORM.target_id == target_id,
                ActionORM.status == ActionStatus.WAITING_FOR_CONFIRMATION,
            )
            .values(
                status=ActionStatus.PENDING,
                confirmation_answered=False,
                confirmation_result=None,
            )
        )

