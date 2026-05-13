from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, String, func, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.distribution_set_software_module import distribution_set_software_module


class DistributionSetORM(Base):
    __tablename__ = 'distribution_sets'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256))
    version: Mapped[str] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(256), nullable=True)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    distribution_type_id: Mapped[int | None] = mapped_column(ForeignKey("distribution_types.id"), nullable=True)

    distribution_type: Mapped[Optional["DistributionTypeORM"]] = relationship("DistributionTypeORM",
                                                                              back_populates="distributions")
    # Связи с другими сущностями
    software_modules: Mapped[list["SoftwareModuleORM"]] = relationship(
        "SoftwareModuleORM",
        secondary=distribution_set_software_module,
        back_populates="distribution_sets"
    )
    targets_assigned: Mapped[list["TargetORM"]] = relationship(
        "TargetORM",
        foreign_keys="[TargetORM.assigned_distribution_set_id]",
        back_populates="assigned_distribution_set"
    )
    targets_installed: Mapped[list["TargetORM"]] = relationship(
        "TargetORM",
        foreign_keys="[TargetORM.installed_distribution_set_id]",
        back_populates="installed_distribution_set"
    )
    actions: Mapped[list["ActionORM"]] = relationship(
        "ActionORM", back_populates="distribution_set"
    )
    distribution_metadata: Mapped[list["DistributionSetMetadataORM"]] = relationship(
        "DistributionSetMetadataORM", back_populates="distribution", cascade="all, delete-orphan"
    )
    rollouts: Mapped[list["RolloutORM"]] = relationship(
        "RolloutORM", back_populates="distribution_set"
    )

