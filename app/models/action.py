import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, ForeignKey, Integer, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from sqlalchemy.dialects.postgresql import UUID
from enum import Enum as PyEnum

from app.db.base import Base


class ActionStatus(str, PyEnum):
    PENDING = "pending" # Создано, готово к выполнению
    WAITING_FOR_CONFIRMATION = "waiting_for_confirmation" # Ожидает ответа оператора
    RUNNING = "running" # Устройство начало установку
    FINISHED = "finished" # Конечное состояние
    ERROR = "error" # Конечное состояние
    CANCELLED = "cancelled" # Конечное состояние


class ActionType(str, PyEnum):
    SOFT = "soft" # Устройство может отложить выполнения
    FORCED = "forced" # Устройство обязано выполнить как можно скорее


class ActionORM(Base):
    __tablename__ = "actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    # При hard delete Target удаляются все связанные Actions
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True),
                                                 ForeignKey("targets.id", ondelete="CASCADE"),
                                                 nullable=False)

    # При delete DS если есть назначение (создано Action) действие отменяется
    distribution_set_id: Mapped[int] = mapped_column(Integer,
                                                     ForeignKey("distribution_sets.id",
                                                                ondelete="RESTRICT"),
                                                     nullable=False)

    rollout_group_id: Mapped[int | None] = mapped_column(ForeignKey("rollout_groups.id"), nullable=True)

    status: Mapped[ActionStatus] = mapped_column(
        SQLEnum(ActionStatus, values_callable=lambda enum: [e.value for e in enum], create_constraint=False),
        nullable=False,
        default=ActionStatus.PENDING)
    type: Mapped[ActionType] = mapped_column(
        SQLEnum(ActionType, values_callable=lambda enum: [e.value for e in enum], create_constraint=False),
        nullable=False,
        default=ActionType.SOFT)

    confirmation_required: Mapped[bool] = mapped_column(default=False, nullable=False)
    confirmation_answered: Mapped[bool] = mapped_column(default=False, nullable=False)
    confirmation_result: Mapped[bool | None] = mapped_column(nullable=True)

    # Когда soft автоматически станет forced
    forcetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Окно в котором разрешено выполнение
    maintenance_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maintenance_window_duration: Mapped[int | None] = mapped_column(Integer, nullable=True)  # seconds

    # Приоритет среди forced
    weight: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Начало и окончание
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # фидбек
    progress: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    last_feedback_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Связи
    target: Mapped["TargetORM"] = relationship("TargetORM", back_populates="actions")
    distribution_set: Mapped["DistributionSetORM"] = relationship("DistributionSetORM")
    rollout_group: Mapped[Optional["RolloutGroupORM"]] = relationship(
        "RolloutGroupORM", back_populates="actions"
    )

