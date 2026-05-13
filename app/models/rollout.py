from enum import Enum
from sqlalchemy import Enum as SQLEnum

from datetime import datetime
from sqlalchemy import String, Integer, ForeignKey, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class RolloutStatus(Enum):
    CREATING = "creating"  # Процесс создания групп запущен
    READY = "ready"  # Готов к запуску
    RUNNING = "running"  # Запущен и выполняется
    PAUSED = "paused"  # Поставлен на паузу
    FINISHED = "finished"  # Успешно завершен
    ERROR = "error"  # Ошибка выполнения


class RolloutORM(Base):
    __tablename__ = "rollouts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Целевой Distribution Set для установки
    distribution_set_id: Mapped[int] = mapped_column(ForeignKey("distribution_sets.id"), nullable=False)

    # RSQL фильтр для выборки целевых устройств
    target_filter_query: Mapped[str] = mapped_column(Text, nullable=False)

    # Параметры автоматической группировки
    amount_groups: Mapped[int] = mapped_column(Integer, nullable=False) # количество групп
    group_size: Mapped[int | None] = mapped_column(Integer, nullable=True) # размер группы (если задан, то amount_groups игнорируется)

    # Статус и статистика
    status: Mapped[RolloutStatus] = mapped_column(
        SQLEnum(RolloutStatus, values_callable=lambda enum: [e.value for e in enum], create_constraint=False),
        nullable=False,
        default=RolloutStatus.CREATING
    )
    total_targets: Mapped[int] = mapped_column(Integer, default=0)
    total_groups: Mapped[int] = mapped_column(Integer, default=0)

    # Пороги для автоматического запуска групп
    success_threshold: Mapped[int] = mapped_column(Integer, default=100) # Процент успеха для запуска следующей группы (0-100)
    error_threshold: Mapped[int] = mapped_column(Integer, default=0) # Процент ошибок, после которого Rollout будет остановлен

    # Отложенное обновление
    forcetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maintenance_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    maintenance_window_duration: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Временные метки
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Связи
    groups: Mapped[list["RolloutGroupORM"]] = relationship(
        "RolloutGroupORM", back_populates="rollout", cascade="all, delete-orphan"
    )
    distribution_set: Mapped["DistributionSetORM"] = relationship(
        back_populates="rollouts"
    )