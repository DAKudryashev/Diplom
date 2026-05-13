from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.software_type import SoftwareTypeORM

from app.schemas.software_types import (
    SoftwareTypeCreate,
    SoftwareTypeUpdate,
    SoftwareTypeOut,
)

from app.repositories.software_type import SoftwareTypeRepository
from app.repositories.software_module import SoftwareRepository


class SoftwareTypeService:
    """Бизнес-логика вокруг SoftwareTypeORM"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.sm_type_repo = SoftwareTypeRepository(db)
        self.software_repo = SoftwareRepository(db)


    # --Helpers--

    async def _get_or_404(self, software_type_id: int) -> SoftwareTypeORM:
        software_type = await self.sm_type_repo.get(software_type_id)
        if not software_type:
            raise HTTPException(
                status_code=404,
                detail="Software Type not found"
            )
        return software_type


    async def _ensure_name_unique(self, name: str | None) -> None:
        if name is None:
            return

        exists_flag = await self.sm_type_repo.is_name_duplicate_exists(name)
        if exists_flag:
            raise HTTPException(
                status_code=409,
                detail="Software Type name already exists"
            )


    # --CRUD--

    async def create(
        self,
        payload: SoftwareTypeCreate,
        created_by: str
    ) -> SoftwareTypeOut:
        """Создает тип Software Module."""
        await self._ensure_name_unique(payload.name)

        software_type = SoftwareTypeORM(
            name=payload.name,
            description=payload.description,
            max_assignments=payload.max_assignments,
            created_by=created_by
        )

        self.db.add(software_type)
        await self.db.commit()
        await self.db.refresh(software_type)

        return SoftwareTypeOut.model_validate(software_type)


    async def update(
        self,
        software_type_id: int,
        payload: SoftwareTypeUpdate
    ) -> SoftwareTypeOut:
        """Обновляет параметры типа Software Module по его ID"""
        software_type = await self._get_or_404(software_type_id)

        # Проверка отсутствия дубликатов имени
        await self._ensure_name_unique(payload.name)

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(software_type, key, value)

        await self.sm_type_repo.touch(software_type_id)

        await self.db.commit()
        await self.db.refresh(software_type)

        return SoftwareTypeOut.model_validate(software_type)


    async def get_all(self) -> list[SoftwareTypeOut]:
        """Возвращает список типов Software Module."""
        software_types = await self.sm_type_repo.get_all()

        return [
            SoftwareTypeOut.model_validate(software_type)
            for software_type in software_types
        ]


    async def get_by_id(
        self,
        software_type_id: int
    ) -> SoftwareTypeOut:
        """Возвращает Software Type по его id."""
        software_type = await self._get_or_404(software_type_id)
        return SoftwareTypeOut.model_validate(software_type)


    async def delete(
        self,
        software_type_id: int
    ) -> None:
        """Удаляет software Set Type."""
        software_type = await self._get_or_404(software_type_id)

        exists_flag = await self.software_repo.is_exists_with_such_type(
            software_type_id
        )
        if exists_flag:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete Software Type in use"
            )

        await self.db.delete(software_type)
        await self.db.commit()