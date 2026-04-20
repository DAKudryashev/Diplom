from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, func, Boolean, Enum, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from enum import Enum as PyEnum

from app.db.base import Base
from app.models.artifact import ArtifactORM
from app.models.distribution_set_software_module import distribution_set_software_module


class SoftwareModuleType(str, PyEnum):
    FIRMWARE = "firmware"   # устройство может иметь только один модуль этого типа
    SOFTWARE = "software"   # устройство может иметь несколько модулей этого типа


class SoftwareModuleORM(Base):
    __tablename__ = 'software_modules'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    version: Mapped[str] = mapped_column(String(64))
    type: Mapped[SoftwareModuleType] = mapped_column(Enum(SoftwareModuleType), nullable=False)
    description: Mapped[str | None] = mapped_column(String(256), nullable=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    artifacts_count: Mapped[int] = mapped_column(Integer, default=0)

    artifacts: Mapped[list[ArtifactORM]] = relationship(
        "ArtifactORM", back_populates="software_module", cascade="all, delete-orphan"
    )

    distribution_sets: Mapped[list["DistributionSetORM"]] = relationship(
        "DistributionSetORM",
        secondary=distribution_set_software_module,
        back_populates="software_modules"
    )