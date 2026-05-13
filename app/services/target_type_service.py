from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.target_type import TargetTypeORM

from app.schemas.target_types import (
    TargetTypeCreate,
    TargetTypeUpdate,
    TargetTypeOut,
    CompatibleDSTypes
)
from app.schemas.distribution_types import DistributionTypeOut

from app.repositories.target_type import TargetTypeRepository
from app.repositories.target import TargetRepository
from app.repositories.distribution_type import DistributionTypeRepository


class TargetTypeService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.t_type_repo = TargetTypeRepository(db)
        self.target_repo = TargetRepository(db)
        self.ds_type_repo = DistributionTypeRepository(db)


    # --Helpers--

    async def _get_target_type_or_404(self, target_type_id: int) -> TargetTypeORM:
        target_type = await self.t_type_repo.get(target_type_id)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target Type not found"
            )
        return target_type


    async def _get_target_type_with_compatible_or_404(
        self,
        target_type_id: int
    ) -> TargetTypeORM:
        target_type = await self.t_type_repo.get_with_compatible_ds_types(target_type_id)
        if not target_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target Type not found"
            )
        return target_type


    async def _check_name_duplicate(self, name: str):
        exists_flag = await self.t_type_repo.is_name_duplicate_exists(name)
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="target type name already exists"
            )



    # --CRUD--

    async def create_target_type(
        self,
        payload: TargetTypeCreate,
        created_by: str
    ) -> TargetTypeOut:
        """
        Создает тип устройства.
        """
        await self._check_name_duplicate(payload.name)

        target_type = TargetTypeORM(
            name=payload.name,
            description=payload.description,
            created_by=created_by
        )

        self.db.add(target_type)
        await self.db.commit()
        await self.db.refresh(target_type)

        return TargetTypeOut.model_validate(target_type)


    async def update_target_type(
        self,
        target_type_id: int,
        payload: TargetTypeUpdate
    ) -> TargetTypeOut:
        """
        Обновляет параметры типа устройств по его ID
        """
        target_type = await self._get_target_type_or_404(target_type_id)

        # Проверка отсутствия дубликатов имени
        if payload.name is not None:
            await self._check_name_duplicate(payload.name)

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(target_type, key, value)

        await self.t_type_repo.touch(target_type_id)

        await self.db.commit()
        await self.db.refresh(target_type)

        return TargetTypeOut.model_validate(target_type)


    async def get_target_types(self) -> list[TargetTypeOut]:
        """
        Возвращает список типов устройств.
        """
        target_types = await self.t_type_repo.get_all()
        return [
            TargetTypeOut.model_validate(target_type)
            for target_type in target_types
        ]


    async def get_target_type_by_id(
        self,
        target_type_id: int
    ) -> TargetTypeOut:
        """
        Возвращает тип устройства по его id.
        """
        target_type = await self._get_target_type_or_404(target_type_id)
        return TargetTypeOut.model_validate(target_type)


    async def delete_target_type(
        self,
        target_type_id: int
    ):
        """
        Удаляет тип устройства.
        """
        target_type = await self._get_target_type_or_404(target_type_id)

        if target_type.locked:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete locked Target Type"
            )

        exists_flag = await self.target_repo.is_exists_with_such_type(target_type_id)
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete Target Type in use"
            )

        await self.db.delete(target_type)
        await self.db.commit()


    async def unlock_target_type(
        self,
        target_type_id: int
    ):
        """
        Разблокирует Target Type
        """
        target_type = await self._get_target_type_or_404(target_type_id)

        if not target_type.locked:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Target type already unlocked"
            )

        # Проверка возможности разблокировки
        exists_flag = await self.target_repo.is_exists_with_such_type_with_assigned_ds(
            target_type.id
        )
        if exists_flag:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot unlock: Target with such Target Type still have assigned Distribution Set"
            )

        await self.t_type_repo.touch(target_type_id)
        target_type.locked = False

        await self.db.commit()


    # --Compatible Distribution Types--

    async def add_compatible_distribution_set_types(
        self,
        target_type_id: int,
        payload: CompatibleDSTypes
    ) -> list[DistributionTypeOut]:
        """
        Добавляет совместимые типы дистрибутивов.
        """
        target_type = await self._get_target_type_with_compatible_or_404(
            target_type_id
        )

        # Загружаем все указанные типы дистрибутивов
        ds_types = await self.ds_type_repo.get_many_by_ids(payload.type_ids)

        # Проверяем, что все ID существуют
        if len(ds_types) != len(payload.type_ids):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Some distribution set types not found"
            )

        # Фильтруем те, которых ещё нет в списке
        existing_ids = {
            ds.id for ds in target_type.compatible_distribution_types
        }
        new_ds_types = [
            ds for ds in ds_types
            if ds.id not in existing_ids
        ]

        # Добавляем новые связи
        target_type.compatible_distribution_types.extend(new_ds_types)

        await self.db.commit()
        await self.db.refresh(
            target_type,
            attribute_names=["compatible_distribution_types"]
        )

        return [
            DistributionTypeOut.model_validate(t)
            for t in target_type.compatible_distribution_types
        ]


    async def get_compatible_distribution_set_types(
        self,
        target_type_id: int
    ) -> list[DistributionTypeOut]:
        """
        Возвращает совместимые типы дистрибутивов.
        """
        target_type = await self._get_target_type_with_compatible_or_404(
            target_type_id
        )

        return [
            DistributionTypeOut.model_validate(t)
            for t in target_type.compatible_distribution_types
        ]


    async def delete_compatible_distribution_set_type(
        self,
        target_type_id: int,
        ds_type_id: int
    ):
        """
        Удаляет совместимость Target Type и Distribution Set Type.
        """
        target_type = await self._get_target_type_with_compatible_or_404(
            target_type_id
        )

        ds_type = await self.ds_type_repo.get(ds_type_id)
        if not ds_type:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Distribution Set Type not found"
            )

        # Проверка связи
        if ds_type not in target_type.compatible_distribution_types:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Compatibility relationship not found"
            )

        target_type.compatible_distribution_types.remove(ds_type)
        await self.db.commit()

