from __future__ import annotations

from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.action import ActionRepository
from app.repositories.artifact import ArtifactRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.target import TargetRepository

from app.models.target import TargetORM, TargetUpdateStatus
from app.models.action import ActionORM, ActionStatus
from app.models.rollout_group import RolloutGroupORM

from app.schemas.ddi import (
    ActionResponse,
    ArtifactLink,
    DeploymentBase,
    FeedbackRequest,
    ConfirmationRequest,
    ConfirmationStatusResponse,
)
from app.schemas.actions import ActionOut


class ActionService:
    """Бизнес-логика вокруг ActionORM для DDI и Management endpoints."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.action_repo = ActionRepository(db)
        self.artifact_repo = ArtifactRepository(db)
        self.ds_repo = DistributionSetRepository(db)
        self.target_repo = TargetRepository(db)


    # --Helpers--

    @staticmethod
    def _ensure_controller_access(
        target: TargetORM,
        controller_id: str,
    ) -> None:
        """
        Resource hiding:
        если токен принадлежит другому controller_id, возвращает 404.
        """
        if target.controller_id != controller_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Controller not found",
            )


    async def _get_action_owned_by_target(
        self,
        target: TargetORM,
        action_id: int,
    ) -> ActionORM:
        """
        Получить Action и убедиться,
        что он принадлежит текущему устройству.
        """
        action = await self.action_repo.get(action_id)

        if not action or action.target_id != target.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Action not found for this target",
            )

        return action


    @staticmethod
    def _build_action_response(
        target: TargetORM,
        action: ActionORM,
    ) -> ActionResponse:
        """
        Сборка ActionResponse.
        """

        ds = action.distribution_set

        if ds is None:
            raise HTTPException(
                status_code=500,
                detail="Distribution set is missing",
            )

        software_modules = []

        for sm in ds.software_modules:
            artifacts = []

            for artifact in sm.artifacts:
                artifacts.append(
                    ArtifactLink(
                        filename=artifact.filename,
                        size=artifact.size,
                        sha256=artifact.sha256,
                        download_url=(
                            f"/ddi/v1/controller/"
                            f"{target.controller_id}/"
                            f"software_modules/{sm.id}/"
                            f"artifacts/{artifact.id}"
                        ),
                    )
                )

            software_modules.append(
                {
                    "name": sm.name,
                    "version": sm.version,
                    "type": sm.type.name if sm.type else "unknown",
                    "artifacts": artifacts,
                }
            )

        deployment = DeploymentBase(
            distribution_set_id=ds.id,
            distribution_set_name=ds.name,
            distribution_set_version=ds.version,
            software_modules=software_modules,
            type=action.type.value,
            confirmation_required=action.confirmation_required,
            forcetime=action.forcetime,
            maintenance_window_start=action.maintenance_window_start,
            maintenance_window_duration=action.maintenance_window_duration,
            weight=action.weight,
        )

        return ActionResponse(
            action_id=action.id,
            deployment=deployment,
            status=action.status.value,
        )


    async def _update_rollout_group_statistics(
        self,
        action: ActionORM,
            increment_type: str
    ) -> int | None:
        """
        increment_type: 'success', 'error', 'cancelled'
        """
        if not action.rollout_group_id:
            return None

        group = await self.db.get(RolloutGroupORM, action.rollout_group_id)
        if group:
            if increment_type == 'success':
                group.success_count += 1
            elif increment_type == 'error':
                group.error_count += 1
            elif increment_type == 'cancelled':
                group.cancelled_count += 1
            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Unexpected increment_type: {increment_type}"
                )
        return group.id


    # --Management--

    async def get_all(self) -> list[ActionOut]:
        """
        Возвращает все существующие Actions
        """

        actions = await self.action_repo.get_all()
        return [ActionOut.model_validate(action) for action in actions]


    async def get_by_id(self, action_id) -> ActionOut:
        """
        Возвращает Action по id
        """

        action = await self.action_repo.get(action_id)
        if not action:
            raise HTTPException(status_code=404, detail="Action not found")

        return ActionOut.model_validate(action)


    # --DDI--

    async def get_next_action_for_controller(
        self,
        target: TargetORM,
        controller_id: str,
    ) -> ActionResponse | None:
        """
        Следующее действие для устройства (PENDING или WAITING_FOR_CONFIRMATION).
        """

        self._ensure_controller_access(target, controller_id)

        # Обновление времени последнего опроса
        await self.target_repo.touch_last_query(target.id)
        await self.db.commit()

        action = await self.action_repo.get_next_for_controller(target.id)

        if not action:
            return None

        return self._build_action_response(target, action)


    async def get_action_details_for_controller(
        self,
        target: TargetORM,
        controller_id: str,
        action_id: int,
    ) -> ActionResponse:
        """
        Детальная информация по Action.
        """

        self._ensure_controller_access(target, controller_id)

        action = await self.action_repo.get_action_details_by_id(action_id)

        if not action or action.target_id != target.id:
            raise HTTPException(
                status_code=404,
                detail="Action not found for this target",
            )

        return self._build_action_response(target, action)


    async def process_feedback(
        self,
        target: TargetORM,
        controller_id: str,
        action_id: int,
        payload: FeedbackRequest,
    ) -> int | None:
        """
        running / finished / error
        """

        self._ensure_controller_access(target, controller_id)

        action = await self._get_action_owned_by_target(
            target,
            action_id,
        )

        now = datetime.now(timezone.utc)
        group_id = None

        if payload.status == "running":
            action.status = ActionStatus.RUNNING
            action.started_at = now

        elif payload.status == "finished":
            action.status = ActionStatus.FINISHED
            action.finished_at = now

            target.installed_distribution_set_id = (
                action.distribution_set_id
            )
            target.update_status = TargetUpdateStatus.IN_SYNC
            target.installation_date = now
            group_id = await self._update_rollout_group_statistics(action, 'success')
        elif payload.status == "error":
            action.status = ActionStatus.ERROR
            action.finished_at = now

            target.update_status = TargetUpdateStatus.ERROR
            group_id = await self._update_rollout_group_statistics(action, 'error')
        else:
            raise HTTPException(
                400,
                "Invalid status, allowed: running, finished, error",
            )
        if payload.progress is not None:
            action.progress = payload.progress
        if payload.message is not None:
            action.message = payload.message
        action.last_feedback_at = datetime.now(timezone.utc)
        await self.db.commit()
        return group_id


    async def get_confirmation_status(
        self,
        target: TargetORM,
        controller_id: str,
        action_id: int,
    ) -> ConfirmationStatusResponse:
        """
        Статус подтверждения Action.
        """

        self._ensure_controller_access(target, controller_id)

        action = await self._get_action_owned_by_target(
            target,
            action_id,
        )

        return ConfirmationStatusResponse(
            action_id=action.id,
            confirmation_required=action.confirmation_required,
            confirmation_answered=action.confirmation_answered,
            confirmation_result=action.confirmation_result,
            status=action.status.value,
        )


    async def process_confirmation_feedback(
        self,
        target: TargetORM,
        controller_id: str,
        action_id: int,
        payload: ConfirmationRequest,
    ) -> int | None:
        """
        confirmed / denied
        """

        self._ensure_controller_access(target, controller_id)

        action = await self._get_action_owned_by_target(
            target,
            action_id,
        )

        if action.status != ActionStatus.WAITING_FOR_CONFIRMATION:
            raise HTTPException(
                409,
                "Action is not waiting for confirmation",
            )

        group_id = None
        if payload.confirmation == "confirmed":
            action.status = ActionStatus.PENDING
            action.confirmation_answered = True
            action.confirmation_result = True

        elif payload.confirmation == "denied":
            action.status = ActionStatus.CANCELLED
            action.confirmation_answered = True
            action.confirmation_result = False
            action.finished_at = datetime.now(timezone.utc)
            group_id = await self._update_rollout_group_statistics(action, 'cancelled')

        else:
            raise HTTPException(
                400,
                "Invalid confirmation value, use 'confirmed' or 'denied'",
            )

        await self.db.commit()
        return group_id


    async def cancel_action(
        self,
        target: TargetORM,
        controller_id: str,
        action_id: int,
    ) -> int | None:
        """
        Отмена Action устройством.
        """

        self._ensure_controller_access(target, controller_id)

        action = await self._get_action_owned_by_target(
            target,
            action_id,
        )

        if action.status in (
            ActionStatus.FINISHED,
            ActionStatus.ERROR,
            ActionStatus.CANCELLED,
        ):
            raise HTTPException(
                409,
                f"Action cannot be cancelled in status {action.status.value}",
            )

        action.status = ActionStatus.CANCELLED
        action.finished_at = datetime.now(timezone.utc)
        group_id = await self._update_rollout_group_statistics(action, 'cancelled')

        await self.db.commit()
        return group_id