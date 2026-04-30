from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, exists, and_, delete

from app.models.distribution_type import DistributionTypeORM
from app.models.software_type import SoftwareTypeORM
from app.models.distribution_type_software_type import distribution_type_software_type


class DistributionTypeRepository:
    """Repository для работы с DistributionTypeORM"""

    def __init__(self, db: AsyncSession):
        self.db = db


    async def get(self, ds_type_id: int) -> DistributionTypeORM | None:
        """
        Получение без связей
        """
        result = await self.db.get(DistributionTypeORM, ds_type_id)
        return result


    async def get_by_name(self, name: str) -> DistributionTypeORM | None:
        """
        Получение по имени
        """

        stmt = (
            select(DistributionTypeORM)
            .where(
                DistributionTypeORM.name == name
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def get_all(self) -> list[DistributionTypeORM]:
        """
        Возвращает все записи в порядке создания
        """

        stmt = (
            select(DistributionTypeORM)
            .order_by(
                DistributionTypeORM.created_at.desc()
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def get_many_by_ids(self, type_ids: list[int]) -> list[DistributionTypeORM]:

        stmt = (
            select(DistributionTypeORM)
            .where(
                DistributionTypeORM.id.in_(type_ids)
            )
        )

        result = await self.db.execute(stmt)
        return result.scalars().all()


    async def touch(self, ds_type_id: int):
        await self.db.execute(
            update(DistributionTypeORM)
            .where(DistributionTypeORM.id == ds_type_id)
            .values(updated_at=datetime.now(timezone.utc))
        )


    async def check_types_relationship(
        self,
        ds_type_id: int,
        sm_type_id: int
    ) -> bool:
        """Проверка наличия связи между типами DS и SM"""

        stmt = (
            exists(distribution_type_software_type)
            .where(
                and_(
                    distribution_type_software_type.c.distribution_set_type_id == ds_type_id,
                    distribution_type_software_type.c.software_module_type_id == sm_type_id
                )
            )
        )

        result = await self.db.execute(select(stmt))
        return result.scalar()


    async def update_types_relationship_is_mandatory(
        self,
        ds_type_id: int,
        sm_type_id: int,
        is_mandatory: bool
    ):
        """Обновление is_mandatory в связи между типами DS и SM"""

        stmt =(
            update(distribution_type_software_type)
            .where(
                and_(
                    distribution_type_software_type.c.distribution_set_type_id == ds_type_id,
                    distribution_type_software_type.c.software_module_type_id == sm_type_id
                )
            )
            .values(
                is_mandatory=is_mandatory
            )
        )

        await self.db.execute(stmt)


    async def get_software_types_with_is_mandatory(self, ds_type_id: int):
        """Возвращает Software Types, связанные с Distribution Type, вместе с is_mandatory."""

        stmt = (
            select(
                SoftwareTypeORM,
                distribution_type_software_type.c.is_mandatory
            )
            .join(
                distribution_type_software_type,
                SoftwareTypeORM.id == distribution_type_software_type.c.software_module_type_id
            )
            .where(
                distribution_type_software_type.c.distribution_set_type_id == ds_type_id # type:ignore
            )
        )

        result = await self.db.execute(stmt)
        return result.all()


    async def get_is_mandatory(
        self,
        ds_type_id: int,
        sm_type_id: int
    ) -> bool | None:
        """Возвращает значение is_mandatory по значениям двух типов."""

        stmt = (
            select(distribution_type_software_type.c.is_mandatory)
            .where(
                and_(
                    distribution_type_software_type.c.distribution_set_type_id == ds_type_id,
                    distribution_type_software_type.c.software_module_type_id == sm_type_id
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()


    async def delete_types_relationship(
        self,
        ds_type_id: int,
        sm_type_id: int
    ) -> None:
        """Удаляет связь между типами DS и SM"""

        stmt = (
            delete(distribution_type_software_type)
            .where(
                and_(
                    distribution_type_software_type.c.distribution_set_type_id == ds_type_id,
                    distribution_type_software_type.c.software_module_type_id == sm_type_id
                )
            )
        )

        result = await self.db.execute(stmt)
        return result.rowcount > 0

    async def get_rules_for_distribution_check(self, ds_type_id: int) -> dict[int, dict]:
        """
        Возвращает словарь:
        {software_module_type_id: {"is_mandatory": bool, "max_assignments": int}}
        """

        stmt = (
            select(
                distribution_type_software_type.c.software_module_type_id,
                distribution_type_software_type.c.is_mandatory,
                SoftwareTypeORM.max_assignments
            )
            .join(SoftwareTypeORM,
                  SoftwareTypeORM.id == distribution_type_software_type.c.software_module_type_id)
            .where(
                distribution_type_software_type.c.distribution_set_type_id == ds_type_id
            )
        )

        result = await self.db.execute(stmt)
        return {
            row[0]: {"is_mandatory": row[1], "max_assignments": row[2]} for row in result.all()
        }

