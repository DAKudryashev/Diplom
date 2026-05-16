from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target import TargetORM, TargetUpdateStatus
from app.models.action import ActionORM, ActionStatus, ActionType

from app.schemas.targets import (
    TargetCreate,
    TargetCreated,
    TargetOut,
    TargetUpdate,
    AssignedTType,
    AssignedDSPut,
    AutoconfirmStatus,
    TargetAutoconfirm,
)
from app.schemas.target_types import TargetTypeOut
from app.schemas.distribution_sets import DistributionSetOut
from app.schemas.actions import ActionOut, ActionStatusOut

from app.core.security import generate_device_token, hash_token

from app.repositories.target import TargetRepository
from app.repositories.action import ActionRepository
from app.repositories.target_type import TargetTypeRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.distribution_type import DistributionTypeRepository
from app.repositories.software_module import SoftwareRepository

from app.services.deployment_service import DeploymentValidator


class TargetService:
    """Бизнес-логика вокруг TargetORM."""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.target_repo = TargetRepository(db)
        self.action_repo = ActionRepository(db)
        self.t_type_repo = TargetTypeRepository(db)
        self.distribution_repo = DistributionSetRepository(db)
        self.ds_type_repo = DistributionTypeRepository(db)
        self.software_repo = SoftwareRepository(db)
        self.deployment_validator = DeploymentValidator(db)


    # --Helpers--

    async def _get_target_or_404(self, controller_id: str) -> TargetORM:
        target = await self.target_repo.get_by_controller_id(controller_id)
        if not target:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target not found"
            )
        return target


    async def _get_distribution_or_404(self, distribution_id: int):
        distribution = await self.distribution_repo.get_full(distribution_id)
        if not distribution:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution set not found"
            )
        return distribution


    async def _check_controller_duplicate(self, controller_id: str):
        exists_flag = await self.target_repo.is_controller_id_duplicated(
            controller_id
        )
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="controller_id already exists"
            )


    # --CRUD--

    async def create_target(
        self,
        payload: TargetCreate,
        created_by: str
    ) -> TargetCreated:
        """
        Создает целевое устройство (Target).
        """
        # Проверка: существует ли устройство с таким controller_id
        await self._check_controller_duplicate(payload.controller_id)

        if payload.security_token:
            token = payload.security_token
            token_hash = hash_token(token)
        else:
            token = generate_device_token()
            token_hash = hash_token(token)

        # Создание устройства
        target = TargetORM(
            controller_id=payload.controller_id,
            name=payload.name,
            description=payload.description,
            security_token_hash=token_hash,
            created_by=created_by
        )

        # Добавление в БД
        self.db.add(target)
        await self.db.commit()
        await self.db.refresh(target)

        response = TargetCreated.model_validate(target)
        # Возврат токена в открытом виде единоразово (при создании устройства)
        response.security_token = token
        return response


    async def update_target(
        self,
        controller_id: str,
        payload: TargetUpdate
    ) -> TargetOut:
        """
        Обновляет параметры Target.
        """
        if payload.controller_id:
            exists_flag = await self.target_repo.is_controller_id_duplicated(
                payload.controller_id
            )
            if exists_flag:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Target with such controller_id already exists"
                )

        target = await self._get_target_or_404(controller_id)

        # Обновляем переданные not_null поля
        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(target, key, value)

        await self.target_repo.touch(controller_id)

        await self.db.commit()
        await self.db.refresh(target)

        return TargetOut.model_validate(target)


    async def get_targets(self) -> list[TargetOut]:
        """
        Возвращает список всех целевых устройств в порядке создания
        (исключая мягко удаленные).
        """
        targets = await self.target_repo.get_all_undeleted()
        return [TargetOut.model_validate(t) for t in targets]


    async def get_target_by_id(
        self,
        controller_id: str
    ) -> TargetOut:
        """
        Возвращает девайс по controller_ID.
        """
        target = await self._get_target_or_404(controller_id)
        return TargetOut.model_validate(target)


    async def delete_target(
        self,
        controller_id: str,
        soft: bool = False
    ) -> set[int]:
        """
        Удаляет девайс по controller_ID (soft=true - оставит запись в БД, Actions отменяются;
        soft=false|null - полностью удалит устройство со всеми связанными Actions).
        """
        target = await self._get_target_or_404(controller_id)

        # Отмена активных действий + обновление статистики rollout groups (при наличии)
        group_ids = await self.action_repo.cancel_all_by_target_id(target.id)

        if soft:
            # Мягкое удаление
            target.deleted = True
            target.assigned_distribution_set_id = None
            target.update_status = TargetUpdateStatus.UNKNOWN
        else:
            await self.db.delete(target)

        await self.db.commit()

        return group_ids


    # --Target Type--

    async def assign_target_type(
        self,
        controller_id: str,
        payload: AssignedTType
    ) -> TargetOut:
        """
        Назначает тип устройства (Target Type) на конкретное устройство (Target).
        """
        target = await self._get_target_or_404(controller_id)

        if target.target_type_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot add Target Type: Target already has a type"
            )

        # Проверка активных Actions
        exists_flag = await self.action_repo.is_active_exists_by_target_id(
            target.id
        )
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot add Target Type to Target with Active Actions"
            )

        target_type = await self.t_type_repo.get(payload.target_type_id)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target Type not found"
            )

        target.target_type_id = target_type.id
        await self.target_repo.touch(controller_id)

        await self.db.commit()
        await self.db.refresh(target)

        return TargetOut.model_validate(target)


    async def get_assigned_target_type(
        self,
        controller_id: str
    ) -> TargetTypeOut:
        """
        Возвращает назначенный на конкретное устройство Target Type.
        """
        target = await self._get_target_or_404(controller_id)

        if not target.target_type_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target does not have assigned Target Type"
            )

        target_type = await self.t_type_repo.get(target.target_type_id)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target Type not found"
            )

        return TargetTypeOut.model_validate(target_type)


    async def unassign_target_type(
        self,
        controller_id: str
    ):
        """
        Удаляет назначение Target Type на устройство (Target).
        """
        target = await self._get_target_or_404(controller_id)

        if not target.target_type_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target does not have assigned Target Type"
            )

        target_type = await self.t_type_repo.get(target.target_type_id)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target Type not found"
            )

        if target_type.locked:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot unassign locked Target Type"
            )

        target.target_type_id = None
        await self.target_repo.touch(controller_id)

        await self.db.commit()


    # --Assigned Distribution Set--

    async def assign_ds_to_target(
        self,
        controller_id: str,
        payload: AssignedDSPut
    ) -> tuple[TargetOut, set[int]]:
        """
        Назначает Distribution Set на целевое устройство (Target).
        Distribution Set и все назначенные на него Software Modules блокируются.
        """
        target = await self._get_target_or_404(controller_id)

        distribution_set = await self._get_distribution_or_404(
            payload.distribution_id
        )

        # Проверка повторного назначения
        await self.deployment_validator.check_same_distribution(
            target,
            payload.distribution_id
        )

        # Проверка совместимости типов
        await self.deployment_validator.check_target_ds_compatibility(
            target,
            distribution_set
        )

        # Проверка состава DS
        await self.deployment_validator.validate_distribution_set_rules(
            distribution_set
        )

        # Отменяем все активные действия
        group_ids = await self.action_repo.cancel_all_by_target_id(target.id)

        # Action для установки DS
        action = ActionORM(
            target_id=target.id,
            distribution_set_id=payload.distribution_id,
            status=(
                ActionStatus.PENDING
                if target.auto_confirm
                else ActionStatus.WAITING_FOR_CONFIRMATION
            ),
            type=ActionType.SOFT,
            confirmation_required=not target.auto_confirm,
            created_at=datetime.now(timezone.utc),
            forcetime=payload.forcetime,
            maintenance_window_start=payload.maintenance_window_start,
            maintenance_window_duration=payload.maintenance_window_duration
        )

        self.db.add(action)

        # Блокировки
        await self.deployment_validator.lock_distribution_and_dependencies(
            target,
            distribution_set
        )

        # Обновление состояния устройства
        target.assigned_distribution_set_id = payload.distribution_id
        target.update_status = TargetUpdateStatus.PENDING

        await self.target_repo.touch(target.controller_id)

        await self.db.commit()
        await self.db.refresh(target)

        return TargetOut.model_validate(target), group_ids


    async def get_assigned_distribution_set(
        self,
        controller_id: str
    ) -> DistributionSetOut:
        """
        Возвращает Distribution Set, назначенный на конкретный Target.
        """
        target = await self._get_target_or_404(controller_id)

        if not target.assigned_distribution_set_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="There is no Distribution Set assigned to this Target"
            )

        distribution = await self.distribution_repo.get_with_software_modules(
            target.assigned_distribution_set_id
        )

        if not distribution:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution Set not found"
            )

        return DistributionSetOut.model_validate(distribution)


    async def unassign_ds_from_target(
        self,
        controller_id: str
    ) -> set[int]:
        """
        Удаляет назначение Distribution Set на устройство.
        """
        target = await self._get_target_or_404(controller_id)

        if not target.assigned_distribution_set_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="There is no Distribution Set assigned to this Target"
            )

        group_ids = await self.action_repo.cancel_all_by_target_id(target.id)

        target.assigned_distribution_set_id = None
        target.update_status = TargetUpdateStatus.UNKNOWN

        await self.target_repo.touch(controller_id)

        await self.db.commit()

        return group_ids


    # --Auto Confirm--

    async def get_auto_confirm(
        self,
        controller_id: str
    ) -> AutoconfirmStatus:
        target = await self._get_target_or_404(controller_id)
        return AutoconfirmStatus(auto_confirm=target.auto_confirm)


    async def change_auto_confirm(
        self,
        controller_id: str,
        patch: AutoconfirmStatus
    ) -> TargetAutoconfirm:
        target = await self._get_target_or_404(controller_id)

        target.auto_confirm = patch.auto_confirm
        await self.target_repo.touch(controller_id)

        # Если включили: подтверждаем все WAITING_FOR_CONFIRMATION Actions автоматически
        if patch.auto_confirm:
            await self.action_repo.confirm_by_target_id(target.id)

        await self.db.commit()

        return TargetAutoconfirm(
            controller_id=controller_id,
            auto_confirm=patch.auto_confirm
        )


    # --Actions--

    async def get_targets_actions(
        self,
        controller_id: str
    ) -> list[ActionOut]:
        target = await self._get_target_or_404(controller_id)

        actions = await self.action_repo.get_all_by_target_id(target.id)

        return [ActionOut.model_validate(a) for a in actions]


    async def get_targets_action_status(
        self,
        controller_id: str,
        action_id: int
    ) -> ActionStatusOut:
        target = await self._get_target_or_404(controller_id)

        action = await self.action_repo.get_by_id_and_target_id(
            action_id,
            target.id
        )

        if not action:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Action not found or do not related to this Target"
            )

        return ActionStatusOut.model_validate(
            {"action_status": action.status}
        )


    async def regenerate_token(self, controller_id: str) -> TargetCreated:
        """Обновляет токен аутентификации устройства, если тот был утерян."""

        target = await self._get_target_or_404(controller_id)
        new_token = generate_device_token()
        target.security_token_hash = hash_token(new_token)
        target.updated_at = datetime.now(timezone.utc)

        await self.db.commit()
        await self.db.refresh(target)

        response = TargetCreated.model_validate(target)
        # Показываем новый токен единоразово (при перезаписи)
        response.security_token = new_token
        return response
