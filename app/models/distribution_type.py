from __future__ import annotations

from datetime import datetime
from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.target_type_compatible_ds import target_type_compatible_ds
from app.models.distribution_type_software_type import distribution_type_software_type


class DistributionTypeORM(Base):
    __tablename__ = 'distribution_types'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), unique=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())

    # Связь с Distribution Set (один ко многим)
    distributions: Mapped[list["DistributionSetORM"]] = relationship("DistributionSetORM",
                                                                     back_populates="distribution_type")
    # Совместимые TargetTypes (многие ко многим)
    compatible_target_types: Mapped[list["TargetTypeORM"]] = relationship(
        "TargetTypeORM",
        secondary=target_type_compatible_ds,
        back_populates="compatible_distribution_types"
    )

    # Связанные SoftwareTypes (многие ко многим)
    software_types = relationship(
        "SoftwareTypeORM",
        secondary=distribution_type_software_type,
        back_populates="distribution_types"
    )

