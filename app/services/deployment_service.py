from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target import TargetORM
from app.models.distribution_set import DistributionSetORM

from app.repositories.target_type import TargetTypeRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.distribution_type import DistributionTypeRepository
from app.repositories.software_module import SoftwareRepository


class DeploymentValidator:
    """Бизнес-логика вокруг процесса назначения DS на Target"""
    def __init__(self, db: AsyncSession):
        self.db = db
        self.t_type_repo = TargetTypeRepository(db)
        self.ds_type_repo = DistributionTypeRepository(db)
        self.distribution_repo = DistributionSetRepository(db)
        self.software_repo = SoftwareRepository(db)

    @staticmethod
    async def check_same_distribution(target: TargetORM, distribution_id: int) -> None:
        """Проверяет, что Distribution Set не назначен повторно."""
        if target.assigned_distribution_set_id == distribution_id:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Distribution set already assigned to this target"
            )


    async def check_target_ds_compatibility(self, target: TargetORM, distribution_set: DistributionSetORM) -> None:
        """Проверяет совместимость типов Target и Distribution Set (если они заданы)."""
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


    async def validate_distribution_set_rules(self, distribution_set: DistributionSetORM) -> None:
        """Проверяет, что состав DS соответствует правилам (обязательные типы, max_occurrences)."""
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


    async def lock_distribution_side(self, distribution_set: DistributionSetORM) -> None:
        """Блокирует Distribution Set, все его Software Modules и Type"""
        if not distribution_set.locked:
            distribution_set.locked = True
            await self.distribution_repo.touch(distribution_set.id)

            for sw in distribution_set.software_modules:
                if not sw.locked:
                    sw.locked = True
                    await self.software_repo.touch(sw.id)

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


    async def lock_target_side(self, target: TargetORM) -> None:
        """Блокирует Target Type, если он задан."""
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


    async def lock_distribution_and_dependencies(self, target: TargetORM, distribution_set: DistributionSetORM) -> None:
        """Полная блокировка для прямого назначения DS на Target."""
        await self.lock_distribution_side(distribution_set)
        await self.lock_target_side(target)