from enum import Enum
from datetime import datetime
from sqlalchemy import String, Integer, ForeignKey, DateTime, func, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.rollout_group_targets import rollout_group_targets


class RolloutGroupStatus(Enum):
    CREATING = "creating"  # Наполнение группы устройствами
    READY = "ready"  # Готова к запуску
    RUNNING = "running"  # Выполняется
    FINISHED = "finished"  # Успешно завершена
    ERROR = "error"  # Остановлена из-за ошибки


class RolloutGroupORM(Base):
    __tablename__ = "rollout_groups"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    rollout_id: Mapped[int] = mapped_column(ForeignKey("rollouts.id"), nullable=False)


    name: Mapped[str] = mapped_column(String(256), nullable=False)
    group_index: Mapped[int] = mapped_column(Integer, nullable=False) # 0-based индекс для порядка

    status: Mapped[RolloutGroupStatus] = mapped_column(
        SQLEnum(RolloutGroupStatus, values_callable=lambda enum: [e.value for e in enum], create_constraint=False),
        nullable=False,
        default=RolloutGroupStatus.CREATING
    )
    total_targets: Mapped[int] = mapped_column(Integer, default=0)

    # Статистика
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    cancelled_count: Mapped[int] = mapped_column(Integer, default=0)

    # Временные метки
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Связи с другими сущностями
    targets: Mapped[list["TargetORM"]] = relationship(
        "TargetORM",
        secondary=rollout_group_targets,
        back_populates="rollout_groups"
    )
    actions: Mapped[list["ActionORM"]] = relationship(
        "ActionORM", back_populates="rollout_group"
    )
    rollout: Mapped["RolloutORM"] = relationship(
        "RolloutORM",
        back_populates="groups"
    )