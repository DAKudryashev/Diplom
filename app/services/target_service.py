from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target import TargetORM, TargetUpdateStatus
from app.models.action import ActionORM, ActionStatus, ActionType

from app.schemas.targets import (
    TargetCreate,
    TargetCreated,
    TargetUpdate,
    AssignedTType,
    AssignedDSPut,
    AutoconfirmStatus,
    TargetAutoconfirm,
)
from app.schemas.target_types import TargetTypeOut
from app.schemas.distribution_sets import DistributionSetOut
from app.schemas.actions import ActionOut, ActionStatusOut

from app.core.security import generate_device_token

from app.repositories.target import TargetRepository
from app.repositories.action import ActionRepository
from app.repositories.target_type import TargetTypeRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.distribution_type import DistributionTypeRepository
from app.repositories.software_module import SoftwareRepository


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


    @staticmethod
    async def _check_same_distribution(target, distribution_id: int):
        if target.assigned_distribution_set_id == distribution_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Distribution set already assigned to this target"
            )


    async def _check_target_ds_compatibility(self, target, distribution_set):
        if target.target_type_id and distribution_set.distribution_type_id:
            exists_flag = await self.t_type_repo.is_compatibility_exists(
                target.target_type_id,
                distribution_set.distribution_type_id
            )
            if not exists_flag:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Target type ID {target.target_type_id} not compatible "
                        f"with DS type ID {distribution_set.distribution_type_id}"
                    )
                )


    async def _validate_distribution_set_rules(self, distribution_set):
        if not distribution_set.distribution_type_id:
            return

        ds_type = distribution_set.distribution_type

        # Получаем правила из связующей таблицы
        rules = await self.ds_type_repo.get_rules_for_distribution_check(ds_type.id)

        # Подсчёт количества модулей каждого типа в DS
        counts = {}
        for sm in distribution_set.software_modules:
            if sm.type_id:
                counts[sm.type_id] = counts.get(sm.type_id, 0) + 1

        # Проверка обязательных типов
        for type_id, rule in rules.items():
            if rule["is_mandatory"] and counts.get(type_id, 0) == 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Missing mandatory software module type (id={type_id})"
                )

            if (
                    rule["max_assignments"] is not None
                    and counts.get(type_id, 0) > rule["max_assignments"]
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Too many modules of type{type_id}: "
                        f"max {rule['max_assignments']}"
                    )
                )

        # Проверка разрешённых типов
        for sm in distribution_set.software_modules:
            if sm.type_id and sm.type_id not in rules:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Software module type {sm.type_id} "
                        f"is not allowed in this distribution set type"
                    )
                )


    async def _lock_distribution_and_dependencies(self, target, distribution_set):
        # Блокируем Distribution Set и Software Modules
        if not distribution_set.locked:
            distribution_set.locked = True
            await self.distribution_repo.touch(distribution_set.id)

            for sw in distribution_set.software_modules:
                if not sw.locked:
                    sw.locked = True
                    await self.software_repo.touch(sw.id)

        # Блокируем Target Type
        if target.target_type_id:
            target_type = await self.t_type_repo.get(target.target_type_id)
            if not target_type:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Target Type assigned to Target not found"
                )

            if not target_type.locked:
                target_type.locked = True
                await self.t_type_repo.touch(target_type.id)

        # Блокируем Distribution Type
        if distribution_set.distribution_type_id:
            distribution_type = await self.ds_type_repo.get(
                distribution_set.distribution_type_id
            )

            if not distribution_type:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Distribution Set Type assigned to Distribution not found"
                )

            if not distribution_type.locked:
                distribution_type.locked = True
                await self.ds_type_repo.touch(distribution_type.id)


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
        payload: TargetCreate
    ) -> TargetCreated:
        """
        Создает целевое устройство (Target).
        """
        # Проверка: существует ли устройство с таким controller_id
        await self._check_controller_duplicate(payload.controller_id)

        device_token = generate_device_token()

        # Создание устройства
        target = TargetORM(
            controller_id=payload.controller_id,
            name=payload.name,
            description=payload.description,
            security_token_hash=device_token
        )

        # Добавление в БД
        self.db.add(target)
        await self.db.commit()
        await self.db.refresh(target)

        return TargetCreated.model_validate(target)


    async def update_target(
        self,
        controller_id: str,
        payload: TargetUpdate
    ) -> TargetCreated:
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

        return TargetCreated.model_validate(target)


    async def get_targets(self) -> list[TargetCreated]:
        """
        Возвращает список всех целевых устройств в порядке создания
        (исключая мягко удаленные).
        """
        targets = await self.target_repo.get_all_undeleted()
        return [TargetCreated.model_validate(t) for t in targets]


    async def get_target_by_id(
        self,
        controller_id: str
    ) -> TargetCreated:
        """
        Возвращает девайс по controller_ID.
        """
        target = await self._get_target_or_404(controller_id)
        return TargetCreated.model_validate(target)


    async def delete_target(
        self,
        controller_id: str,
        soft: bool = False
    ):
        """
        Удаляет девайс по controller_ID (soft=true - оставит запись в БД, Actions отменяются;
        soft=false|null - полностью удалит устройство со всеми связанными Actions).
        """
        target = await self._get_target_or_404(controller_id)

        if soft:
            # Мягкое удаление
            target.deleted = True
            target.assigned_distribution_set_id = None
            target.update_status = TargetUpdateStatus.UNKNOWN

            # Отмена активных действий
            await self.action_repo.cancel_all_by_target_id(target.id)
        else:
            # Жёсткое удаление
            await self.db.delete(target)

        await self.db.commit()


    # --Target Type--

    async def assign_target_type(
        self,
        controller_id: str,
        payload: AssignedTType
    ) -> TargetCreated:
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

        return TargetCreated.model_validate(target)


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
    ) -> TargetCreated:
        """
        Назначает Distribution Set на целевое устройство (Target).
        Distribution Set и все назначенные на него Software Modules блокируются.
        """
        target = await self._get_target_or_404(controller_id)

        distribution_set = await self._get_distribution_or_404(
            payload.distribution_id
        )

        # Проверка повторного назначения
        await self._check_same_distribution(target, payload.distribution_id)

        # Проверка совместимости типов
        await self._check_target_ds_compatibility(target, distribution_set)

        # Проверка состава DS
        await self._validate_distribution_set_rules(distribution_set)

        # Отменяем все активные действия
        await self.action_repo.cancel_all_by_target_id(target.id)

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
            created_at=datetime.now(timezone.utc)
        )

        self.db.add(action)

        # Блокировки
        await self._lock_distribution_and_dependencies(target, distribution_set)

        # Обновление состояния устройства
        target.assigned_distribution_set_id = payload.distribution_id
        target.update_status = TargetUpdateStatus.PENDING

        await self.target_repo.touch(target.controller_id)

        await self.db.commit()
        await self.db.refresh(target)

        return TargetCreated.model_validate(target)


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
    ):
        """
        Удаляет назначение Distribution Set на устройство.
        """
        target = await self._get_target_or_404(controller_id)

        if not target.assigned_distribution_set_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="There is no Distribution Set assigned to this Target"
            )

        await self.action_repo.cancel_all_by_target_id(target.id)

        target.assigned_distribution_set_id = None
        target.update_status = TargetUpdateStatus.UNKNOWN

        await self.target_repo.touch(controller_id)

        await self.db.commit()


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