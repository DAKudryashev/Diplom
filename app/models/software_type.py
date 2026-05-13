from __future__ import annotations

from datetime import datetime
from sqlalchemy import String, Boolean, DateTime, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.distribution_type_software_type import distribution_type_software_type


class SoftwareTypeORM(Base):
    __tablename__ = 'software_types'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), unique=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())

    max_assignments: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = неограниченно

    # Связь с SoftwareModule
    software_modules: Mapped[list["SoftwareModuleORM"]] = relationship(back_populates="type")

    distribution_types = relationship(
        "DistributionTypeORM",
        secondary=distribution_type_software_type,
        back_populates="software_types"
    )