from __future__ import annotations

from datetime import datetime
from sqlalchemy import String, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base
from app.models.target_type_compatible_ds import target_type_compatible_ds


class TargetTypeORM(Base):
    __tablename__ = 'target_types'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), unique=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())

    # Связь с Target (один ко многим)
    targets: Mapped[list["TargetORM"]] = relationship("TargetORM", back_populates="target_type")

    # Многие ко многим с типами Distribution Set
    compatible_distribution_types: Mapped[list["DistributionTypeORM"]] = relationship(
        "DistributionTypeORM",
        secondary=target_type_compatible_ds,
        back_populates="compatible_target_types"
    )