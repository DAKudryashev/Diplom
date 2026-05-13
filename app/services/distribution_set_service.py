from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.target import TargetRepository
from app.repositories.action import ActionRepository
from app.repositories.software_module import SoftwareRepository
from app.repositories.distribution_type import DistributionTypeRepository

from app.schemas.distribution_sets import (
    DistributionSetCreate,
    DistributionSetUpdate,
    DistributionSetCreated,
    DistributionSetOut,
    AssignedSMPut,
    AssignedDSType,
)
from app.schemas.distribution_types import DistributionTypeOut
from app.schemas.software_modules import SoftwareModuleCreated

from app.models.distribution_set import DistributionSetORM


class DistributionSetService:
    """Сервис бизнес-логики для работы с Distribution Set"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = DistributionSetRepository(db)
        self.target_repo = TargetRepository(db)
        self.action_repo = ActionRepository(db)
        self.software_repo = SoftwareRepository(db)
        self.type_repo = DistributionTypeRepository(db)


    # --CRUD--

    async def create(
        self,
        payload: DistributionSetCreate,
        created_by: str
    ) -> DistributionSetCreated:
        """Создает Distribution Set."""

        distribution = DistributionSetORM(
            name=payload.name,
            version=payload.version,
            description=payload.description,
            created_by=created_by
        )

        self.db.add(distribution)
        await self.db.commit()
        await self.db.refresh(distribution)

        return DistributionSetCreated.model_validate(distribution)


    async def update(
        self,
        distribution_id: int,
        payload: DistributionSetUpdate,
    ) -> DistributionSetOut:
        """Обновляет Distribution Set."""

        distribution = await self.repo.get_with_software_modules(distribution_id)
        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution not found")

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(distribution, key, value)

        await self.repo.touch(distribution_id)

        await self.db.commit()
        await self.db.refresh(distribution)

        return DistributionSetOut.model_validate(distribution)


    async def get_all(self) -> list[DistributionSetOut]:
        """Возвращает список Distribution Set."""

        distributions = await self.repo.get_all_with_software_modules()
        return [DistributionSetOut.model_validate(i) for i in distributions]


    async def get_by_id(self, distribution_id: int) -> DistributionSetOut:
        """Возвращает Distribution Set по id."""

        distribution = await self.repo.get_with_software_modules(distribution_id)
        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution not found")

        return DistributionSetOut.model_validate(distribution)


    async def delete(self, distribution_id: int) -> None:
        """Удаляет Distribution Set."""

        distribution = await self.repo.get(distribution_id)
        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution not found")
        if distribution.locked:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot delete locked Distribution Set. It may have Actions uncompleted",
            )

        distribution.deleted = True
        await self.repo.touch(distribution_id)

        await self.db.commit()


    async def unlock(self, distribution_id: int) -> None:
        """Снимает блокировку."""

        distribution = await self.repo.get(distribution_id)
        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution set not found")
        if not distribution.locked:
            raise HTTPException(status.HTTP_409_CONFLICT, "Distribution set is not locked")

        target = await self.target_repo.get_first_by_assigned_ds(distribution_id)
        if target:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot unlock: Distribution Set is still assigned to some Targets",
            )

        distribution.locked = False
        await self.repo.touch(distribution_id)

        await self.db.commit()


    # --Distribution Set Type--

    async def assign_type(
        self,
        distribution_id: int,
        payload: AssignedDSType,
    ) -> DistributionSetOut:
        """Назначает Distribution Type."""

        distribution = await self.repo.get_with_software_modules(distribution_id)
        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution set not found")
        if distribution.distribution_type_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Distribution Set already has assigned type",
            )

        active_action = await self.action_repo.get_first_active_by_distribution(
            distribution_id
        )
        if active_action:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot change Distribution Type while active Actions exist",
            )

        distribution_type = await self.type_repo.get(
            payload.distribution_type_id
        )
        if not distribution_type:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution Type not found")

        distribution.distribution_type_id = distribution_type.id
        await self.repo.touch(distribution_id)

        await self.db.commit()
        await self.db.refresh(distribution)

        return DistributionSetOut.model_validate(distribution)


    async def get_assigned_type(
        self,
        distribution_id: int,
    ) -> DistributionTypeOut:
        """Возвращает назначенный Distribution Type."""

        distribution = await self.repo.get(distribution_id)

        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution set not found")

        if not distribution.distribution_type_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Distribution Set does not have assigned Distribution Type",
            )

        item = await self.type_repo.get(distribution.distribution_type_id)

        if not item:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution Type not found")

        return DistributionTypeOut.model_validate(item)


    async def unassign_type(self, distribution_id: int) -> None:
        """Удаляет назначенный Distribution Type."""

        distribution = await self.repo.get(distribution_id)

        if not distribution:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution set not found")

        if not distribution.distribution_type_id:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Distribution Set does not have assigned Distribution Type",
            )

        distribution_type = await self.type_repo.get(
            distribution.distribution_type_id
        )

        if not distribution_type:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Distribution Type not found")

        if distribution_type.locked:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot unassign locked Distribution Type",
            )

        distribution.distribution_type_id = None
        await self.repo.touch(distribution_id)

        await self.db.commit()


    # --Assigned Software Modules--

    async def assign_software(
        self,
        distribution_id: int,
        payload: AssignedSMPut,
    ) -> DistributionSetOut:
        """Назначает Software Module."""

        distribution = await self.repo.get_with_software_modules(distribution_id)

        if not distribution:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution Set not found"
            )

        if distribution.locked:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot modify locked Distribution Set",
            )

        software = await self.software_repo.get(payload.software_module_id)

        if not software:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Software module not found")

        if software in distribution.software_modules:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Software module already assigned",
            )

        is_valid = await self.repo.check_software_compatibility(
            distribution,
            software,
        )

        if not is_valid:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Software module type is not compatible",
            )

        distribution.software_modules.append(software)
        await self.repo.touch(distribution_id)

        await self.db.commit()
        await self.db.refresh(
            distribution,
            attribute_names=["software_modules"],
        )

        return DistributionSetOut.model_validate(distribution)


    async def get_assigned_software_modules(
        self,
        distribution_id: int
    ) -> list[SoftwareModuleCreated]:
        """Возвращает список назначенных Software Modules"""

        distribution = await self.repo.get_with_software_modules(distribution_id)
        if not distribution:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution Set not found"
            )

        return [SoftwareModuleCreated.model_validate(software) for software in distribution.software_modules]


    async def unassign_software(
        self,
        distribution_id: int,
        software_id: int,
    ) -> None:
        """Удаляет назначение Software Module."""

        distribution = await self.repo.get_with_software_modules(distribution_id)

        if not distribution:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution Set not found"
            )

        if distribution.locked:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cannot modify locked Distribution Set",
            )

        software = await self.software_repo.get(software_id)

        if not software:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Software Module not found"
            )

        if software not in distribution.software_modules:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Software module is not assigned",
            )

        distribution.software_modules.remove(software)
        await self.repo.touch(distribution_id)

        await self.db.commit()

