from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RolloutGroupORM
from app.repositories.rollout import RolloutRepository
from app.repositories.distribution_set import DistributionSetRepository

from app.models.rollout import RolloutORM, RolloutStatus
from app.models.rollout_group import RolloutGroupStatus

from app.schemas.rollouts import (RolloutCreate,
                                  RolloutUpdate,
                                  RolloutCreated,
                                  RolloutOut,
                                  RolloutGroupOut)
from app.schemas.targets import TargetCreated

from app.services.deployment_service import DeploymentValidator


class RolloutService:
    """Бизнес-логика вокруг RolloutORM и RolloutGroupORM для Management endpoints."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = RolloutRepository(db)
        self.ds_repo = DistributionSetRepository(db)


    # --CRUD--

    async def create(
        self,
        payload: RolloutCreate,
        created_by: str
    ) -> RolloutCreated:
        # Дубликаты имени Rollout
        exists_flag = await self.repo.is_rollout_name_exists(payload.name)
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Rollout name already exists"
            )

        # Проверяем Distribution Set
        ds = await self.ds_repo.get_with_software_modules_and_type(payload.distribution_set_id)
        if not ds:
            raise HTTPException(status_code=404, detail="Distribution set not found")
        if ds.locked:
            raise HTTPException(status_code=409, detail="Distribution set is locked, cannot create rollout")

        # Валидация состава DS (обязательные модули, max_assignments)
        validator = DeploymentValidator(self.db)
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
            group_size=payload.group_size,
            success_threshold=payload.success_threshold,
            error_threshold=payload.error_threshold,
            status=RolloutStatus.CREATING,
            created_by=created_by
        )
        self.db.add(rollout)
        await self.db.commit()
        await self.db.refresh(rollout)

        return RolloutCreated.model_validate(rollout)


    async def update(self, rollout_id: int, payload: RolloutUpdate) -> RolloutCreated:
        rollout = await self.repo.get(rollout_id)
        if not rollout:
            raise HTTPException(404, "Rollout not found")

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(rollout, key, value)

        await self.db.commit()
        await self.db.refresh(rollout)
        return RolloutCreated.model_validate(rollout)


    async def get_all(self) -> list[RolloutOut]:
        rollouts = await self.repo.get_all_with_groups()
        return [RolloutOut.model_validate(rollout) for rollout in rollouts]


    async def get_one(self, rollout_id: int) -> RolloutOut:
        rollout = await self.repo.get_with_groups(rollout_id)
        if not rollout:
            raise HTTPException(404, "Rollout not found")

        return RolloutOut.model_validate(rollout)


    async def delete(self, rollout_id: int) -> None:
        rollout = await self.repo.get(rollout_id)
        if not rollout:
            raise HTTPException(404, "Rollout not found")

        await self.db.delete(rollout)
        await self.db.commit()


    # --Management--

    async def start(self, rollout_id: int) -> tuple[RolloutOut, int]:
        # Загружаем Rollout вместе с группами (нужна первая группа)
        rollout = await self.repo.get_with_groups(rollout_id)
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
        await self.db.commit()
        await self.db.refresh(rollout)

        return RolloutOut.model_validate(rollout), first_group.id


    async def pause(self, rollout_id: int) -> RolloutOut:
        rollout = await self.repo.get_with_groups(rollout_id)
        if not rollout:
            raise HTTPException(status_code=404, detail="Rollout not found")
        if rollout.status != RolloutStatus.RUNNING:
            raise HTTPException(status_code=409, detail="Rollout can be paused only when it's RUNNING")
        rollout.status = RolloutStatus.PAUSED
        await self.db.commit()
        await self.db.refresh(rollout)

        return RolloutOut.model_validate(rollout)


    async def resume(self, rollout_id: int) -> tuple[RolloutOut, list[RolloutGroupORM]]:
        rollout = await self.repo.get_with_groups(rollout_id)
        if not rollout:
            raise HTTPException(status_code=404, detail="Rollout not found")
        if rollout.status != RolloutStatus.PAUSED:
            raise HTTPException(status_code=409, detail="Rollout can be resumed only when it's PAUSED")

        rollout.status = RolloutStatus.RUNNING
        await self.db.commit()
        await self.db.refresh(rollout)

        # После возобновления проверяем все незавершённые группы, чтобы при необходимости запустить следующую
        groups = await self.repo.get_active_groups(rollout_id)

        return RolloutOut.model_validate(rollout), groups


    async def trigger_next_group(self, rollout_id: int) -> tuple[RolloutOut, int]:
        # Загружаем rollout с группами
        rollout = await self.repo.get_with_groups(rollout_id)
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

        return RolloutOut.model_validate(rollout), next_group.id


    async def get_groups(self, rollout_id: int) -> list[RolloutGroupOut]:
        rollout_groups = await self.repo.get_all_groups(rollout_id)
        if not rollout_groups:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rollout not found"
            )
        return [RolloutGroupOut.model_validate(rollout_group) for rollout_group in rollout_groups]


    async def get_targets(self, rollout_id: int, group_id: int) -> list[TargetCreated]:
        rollout = await self.repo.get(rollout_id)
        if not rollout:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rollout not found"
            )

        group = await self.repo.get_group_with_targets(rollout_id, group_id)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rollout Group not found"
            )

        return [TargetCreated.model_validate(target) for target in group.targets]