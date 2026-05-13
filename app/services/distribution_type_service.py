from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.distribution_types import (
    DistributionTypeCreate,
    DistributionTypeUpdate,
    DistributionTypeOut,
    LinkRequest,
    SoftwareTypeWithMandatoryOut,
)

from app.models.distribution_type import DistributionTypeORM
from app.models.distribution_type_software_type import distribution_type_software_type

from app.repositories.distribution_type import DistributionTypeRepository
from app.repositories.distribution_set import DistributionSetRepository
from app.repositories.software_type import SoftwareTypeRepository


class DistributionTypeService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.type_repo = DistributionTypeRepository(db)
        self.distribution_repo = DistributionSetRepository(db)
        self.sm_type_repo = SoftwareTypeRepository(db)


    # --CRUD--

    async def create(
        self,
        payload: DistributionTypeCreate,
        created_by: str
    ) -> DistributionTypeOut:
        """Создает тип Distribution Set."""

        distribution_type = await self.type_repo.get_by_name(payload.name)

        if distribution_type:
            raise HTTPException(
                status_code=409,
                detail="Distribution Type name already exists"
            )

        distribution_type = DistributionTypeORM(
            name=payload.name,
            description=payload.description,
            created_by=created_by
        )

        self.db.add(distribution_type)
        await self.db.commit()
        await self.db.refresh(distribution_type)

        return DistributionTypeOut.model_validate(distribution_type)


    async def update(
        self,
        distribution_type_id: int,
        payload: DistributionTypeUpdate
    ) -> DistributionTypeOut:
        """Обновляет параметры типа Distribution Set по его ID"""

        distribution_type = await self.type_repo.get(distribution_type_id)

        if not distribution_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution Type not found"
            )

        # Проверка отсутствия дубликатов имени
        duplicate = await self.type_repo.get_by_name(payload.name)

        if duplicate and duplicate.id != distribution_type_id:
            raise HTTPException(
                status_code=409,
                detail="Distribution Type name already exists"
            )

        update_data = payload.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            setattr(distribution_type, key, value)

        await self.type_repo.touch(distribution_type_id)

        await self.db.commit()
        await self.db.refresh(distribution_type)

        return DistributionTypeOut.model_validate(distribution_type)


    async def get_all(self) -> list[DistributionTypeOut]:
        """Возвращает список типов Distribution Set."""

        distribution_types = await self.type_repo.get_all()

        return [
            DistributionTypeOut.model_validate(item)
            for item in distribution_types
        ]


    async def get_by_id(
        self,
        distribution_type_id: int
    ) -> DistributionTypeOut:
        """Возвращает Distribution Type по его id."""

        distribution_type = await self.type_repo.get(distribution_type_id)

        if not distribution_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution Type not found"
            )

        return DistributionTypeOut.model_validate(distribution_type)


    async def delete(
        self,
        distribution_type_id: int
    ) -> None:
        """Удаляет Distribution Set Type."""

        distribution_type = await self.type_repo.get(distribution_type_id)

        if not distribution_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution Type not found"
            )

        if distribution_type.locked:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete locked Distribution Type"
            )

        exists_flag = await self.distribution_repo.is_exists_by_type_id(
            distribution_type_id
        )

        if exists_flag:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete Distribution Type in use"
            )

        await self.db.delete(distribution_type)
        await self.db.commit()


    async def unlock(
        self,
        distribution_type_id: int
    ) -> None:
        """Разблокирует Distribution Type"""

        distribution_type = await self.type_repo.get(distribution_type_id)

        if not distribution_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution Type not found"
            )

        if not distribution_type.locked:
            raise HTTPException(
                status_code=409,
                detail="Distribution Type already unlocked"
            )

        # Проверяем, существует ли хотя бы один locked DistributionSet
        exists_flag = await self.distribution_repo.is_exists_locked_by_type_id(
            distribution_type_id
        )

        if exists_flag:
            raise HTTPException(
                status_code=409,
                detail="Cannot unlock: some Distributions with this Type are still locked"
            )

        distribution_type.locked = False
        await self.type_repo.touch(distribution_type_id)

        await self.db.commit()


    # --Relationships with Software Module Types_

    async def add_links(
        self,
        distribution_type_id: int,
        payload: LinkRequest
    ) -> dict:
        """Добавляет список обязательных и опциональных связей с типами Software Modules"""

        distribution_type = await self.type_repo.get(distribution_type_id)

        if not distribution_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution Set Type not found"
            )

        # Загружаем все SoftwareModuleType по ID
        sm_type_ids = [
            link.software_module_type_id
            for link in payload.links
        ]

        sm_types = await self.sm_type_repo.get_many_by_ids(sm_type_ids)

        if len(sm_types) != len(sm_type_ids):
            raise HTTPException(
                status_code=409,
                detail="Some Software Module Types not found"
            )

        # Формируем связи
        for link in payload.links:

            # Проверяем, не существует ли уже такая связь
            existing_flag = await self.type_repo.check_types_relationship(
                distribution_type_id,
                link.software_module_type_id
            )

            # Если существует, обновляем флаг is_mandatory
            if existing_flag:
                await self.type_repo.update_types_relationship_is_mandatory(
                    distribution_type_id,
                    link.software_module_type_id,
                    link.is_mandatory
                )

            # Иначе вставляем
            else:
                await self.db.execute(
                    distribution_type_software_type.insert().values(
                        distribution_set_type_id=distribution_type_id,
                        software_module_type_id=link.software_module_type_id,
                        is_mandatory=link.is_mandatory
                    )
                )

        await self.db.commit()

        return {"status": "ok"}


    async def get_links(
        self,
        distribution_type_id: int
    ) -> list[SoftwareTypeWithMandatoryOut]:
        """Возвращает список обязательных и опциональных связей с типами Software Modules"""

        ds_type = await self.type_repo.get(distribution_type_id)

        if not ds_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution set type not found"
            )

        rows = await self.type_repo.get_software_types_with_is_mandatory(
            distribution_type_id
        )

        response = []

        for sm_type, is_mandatory in rows:
            response.append(
                SoftwareTypeWithMandatoryOut(
                    id=sm_type.id,
                    name=sm_type.name,
                    description=sm_type.description,
                    max_assignments=sm_type.max_assignments,
                    is_mandatory=is_mandatory,
                    created_at=sm_type.created_at,
                    created_by=sm_type.created_by,
                    updated_at=sm_type.updated_at
                )
            )

        return response


    async def get_link(
        self,
        distribution_type_id: int,
        software_type_id: int
    ) -> SoftwareTypeWithMandatoryOut:
        """Возвращает (при наличии) связь между конкретными Distribution Set Type и Software Module Type."""

        # Проверяем существование Distribution Set Type
        ds_type = await self.type_repo.get(distribution_type_id)

        if not ds_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution set type not found"
            )

        # Проверяем существование Software Module Type
        sm_type = await self.sm_type_repo.get(software_type_id)

        if not sm_type:
            raise HTTPException(
                status_code=404,
                detail="Software module type not found"
            )

        # Получаем флаг is_mandatory из связующей таблицы
        is_mandatory = await self.type_repo.get_is_mandatory(
            distribution_type_id,
            software_type_id
        )

        if is_mandatory is None:
            raise HTTPException(
                status_code=404,
                detail="Software module type is not linked to this distribution set type"
            )

        return SoftwareTypeWithMandatoryOut(
            id=sm_type.id,
            name=sm_type.name,
            description=sm_type.description,
            max_assignments=sm_type.max_assignments,
            is_mandatory=is_mandatory,
            created_at=sm_type.created_at,
            created_by=sm_type.created_by,
            updated_at=sm_type.updated_at
        )


    async def delete_link(
        self,
        distribution_type_id: int,
        software_type_id: int
    ) -> None:
        """Удаляет (при наличии) связь между конкретными Distribution Set Type и Software Module Type."""

        # Проверяем существование Distribution Set Type
        ds_type = await self.type_repo.get(distribution_type_id)

        if not ds_type:
            raise HTTPException(
                status_code=404,
                detail="Distribution set type not found"
            )

        # Проверяем существование Software Module Type
        sm_type = await self.sm_type_repo.get(software_type_id)

        if not sm_type:
            raise HTTPException(
                status_code=404,
                detail="Software module type not found"
            )

        # Удаляем запись из связующей таблицы
        deleted = await self.type_repo.delete_types_relationship(
            distribution_type_id,
            software_type_id
        )

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="Link between these types not found"
            )

        await self.db.commit()