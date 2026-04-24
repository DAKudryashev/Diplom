from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.action import ActionORM, ActionStatus
from app.models.distribution_set import DistributionSetORM
from app.models.software_module import SoftwareModuleORM


class ActionRepository:
    """
    Repository для работы с ActionORM.
    """

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, action_id: int) -> ActionORM | None:
        """
        Простое получение Action без связей.
        """
        return await self.db.get(ActionORM, action_id)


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


    # async def get_by_distribution(self, distribution_id: int) -> list[ActionORM]:
    #     """
    #     Все действия для distribution set
    #     """
    #
    #     stmt = select(ActionORM).where(
    #         ActionORM.distribution_set_id == distribution_id,
    #         ActionORM.status.in_([
    #             ActionStatus.PENDING,
    #             ActionStatus.RUNNING,
    #             ActionStatus.WAITING_FOR_CONFIRMATION,
    #         ])
    #     )
    #
    #     result = await self.db.execute(stmt)
    #     return result.scalars().all()


    # async def get_by_software_module(self, software_id: int) -> list[ActionORM]:
    #     """
    #     Actions через join на modules
    #     """
    #
    #     stmt = (
    #         select(ActionORM)
    #         .join(ActionORM.distribution_set)
    #         .join(DistributionSetORM.software_modules)
    #         .where(
    #             SoftwareModuleORM.id == software_id,
    #             ActionORM.status.in_([
    #                 ActionStatus.PENDING,
    #                 ActionStatus.RUNNING,
    #                 ActionStatus.WAITING_FOR_CONFIRMATION,
    #             ])
    #         )
    #     )
    #
    #     result = await self.db.execute(stmt)
    #     return result.scalars().all()


    # async def cancel_for_target(self, target_id: str) -> None:
    #     """
    #     Отмена всех активных действий устройства
    #     """
    #
    #     await self.db.execute(
    #         update(ActionORM)
    #         .where(
    #             ActionORM.target_id == target_id,
    #             ActionORM.status.in_([
    #                 ActionStatus.PENDING,
    #                 ActionStatus.RUNNING,
    #                 ActionStatus.WAITING_FOR_CONFIRMATION,
    #             ])
    #         )
    #         .values(
    #             status=ActionStatus.CANCELLED,
    #             finished_at=datetime.now(timezone.utc),
    #         )
    #     )


    # async def reset_waiting_confirmation(self, target_id: str) -> None:
    #     """
    #     Сброс WAITING_FOR_CONFIRMATION обратно в PENDING
    #     """
    #
    #     await self.db.execute(
    #         update(ActionORM)
    #         .where(
    #             ActionORM.target_id == target_id,
    #             ActionORM.status == ActionStatus.WAITING_FOR_CONFIRMATION,
    #         )
    #         .values(
    #             status=ActionStatus.PENDING,
    #             confirmation_answered=False,
    #             confirmation_result=None,
    #         )
    #     )


    # async def update_status(
    #     self,
    #     action_id: int,
    #     status: ActionStatus,
    #     finished: bool = False,
    # ) -> None:
    #     """
    #     Обновление статуса Action
    #     """
    #
    #     values = {
    #         "status": status,
    #     }
    #
    #     if finished:
    #         values["finished_at"] = datetime.now(timezone.utc)
    #
    #     await self.db.execute(
    #         update(ActionORM)
    #         .where(ActionORM.id == action_id)
    #         .values(**values)
    #     )


    # async def get_by_id_and_target_id(self, action_id, target_id):
    #     stmt = select(ActionORM).where(
    #         ActionORM.id == action_id,
    #         ActionORM.target_id == target_id
    #     )
    #
    #     result = await self.db.execute(stmt)
    #     return result.scalar_one_or_none()