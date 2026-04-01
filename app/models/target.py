from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import DateTime, String, func, Boolean, ForeignKey, Enum as SQLEnum, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


# class TargetORM(Base):
#     __tablename__ = "targets"
#
#     id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
#
#     controller_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
#     name: Mapped[str] = mapped_column(String(256))
#     description: Mapped[str | None] = mapped_column(String(256), nullable=True)
#
#     satus: Mapped[str] = mapped_column(String(16), default='OFFLINE')
#     last_poll: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
#     created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
#     last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
#     auto_confirm: Mapped[bool] = mapped_column(Boolean, default=False)
#     installed_ds_id: Mapped[uuid.UUID | None] = mapped_column(
#         UUID(as_uuid=True),
#         ForeignKey('distribution_sets.id', ondelete='SET NULL'),
#         nullable=True,
#         default=None
#     )
#     assigned_ds_id: Mapped[uuid.UUID | None] = mapped_column(
#         UUID(as_uuid=True),
#         ForeignKey('distribution_sets.id', ondelete='SET NULL'),
#         nullable=True,
#         default=None
#     )
#     target_type_id: Mapped[uuid.UUID | None] = mapped_column(
#         UUID(as_uuid=True),
#         ForeignKey('target_types.id', ondelete='SET NULL'),
#         nullable=True,
#         default=None
#     )
#
#     # Store only token hash (never plaintext token)
#     # token_hash: Mapped[str] = mapped_column(String(255))
#
#
#     # assignments: Mapped[list["Assignment"]] = relationship(back_populates="target")


class TargetUpdateStatus(str, Enum):
    UNKNOWN = "unknown" # Устройство создано (например, через API), но ещё ни разу не связалось с сервером.
    REGISTERED = "registered" # Устройство зарегистрировано (первый опрос), но Distribution Set не назначен.
    IN_SYNC = "in_sync" # Назначенный Distribution Set установлен и синхронизирован.
    PENDING = "pending" # Назначенный Distribution Set ещё не подтверждён (установка не завершена).
    ERROR = "error" # Ошибка при установке назначенного Distribution Set.


class TargetORM(Base):
    __tablename__ = "targets"

    # Первичный ключ
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Бизнес-идентификатор
    controller_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(256))

    # Основные атрибуты
    description: Mapped[str | None] = mapped_column(String(512), nullable=True)
    address: Mapped[str | None] = mapped_column(String(256), nullable=True)   # Последний известный IP адрес
    security_token_hash: Mapped[str] = mapped_column(String(255))  # Для аутентификации

    # Состояние
    deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    auto_confirm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    update_status: Mapped[TargetUpdateStatus] = mapped_column(
        SQLEnum(TargetUpdateStatus), nullable=False, default=TargetUpdateStatus.UNKNOWN
    )
    last_target_query_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    installation_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Внешние ключи
    assigned_distribution_set_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("distribution_sets.id"),
        nullable=True
    )
    installed_distribution_set_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("distribution_sets.id"),
        nullable=True
    )
    # target_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("target_types.id"), nullable=True)

    # Связи с другими сущностями
    assigned_distribution_set: Mapped[Optional["DistributionSetORM"]] = relationship(
        "DistributionSetORM", foreign_keys=[assigned_distribution_set_id]
    )
    installed_distribution_set: Mapped[Optional["DistributionSetORM"]] = relationship(
        "DistributionSetORM", foreign_keys=[installed_distribution_set_id]
    )
    # target_type: Mapped["TargetTypeORM" | None] = relationship("TargetTypeORM", back_populates="targets")

    # Метаданные (ключ-значение)
    # metadata: Mapped[list[TargetMetadataORM]] = relationship(
    #     "TargetMetadataORM", back_populates="target", cascade="all, delete-orphan"
    # )
    # # Атрибуты (ключ-значение, обычно динамические от устройства)
    # attributes: Mapped[list[TargetAttributesORM]] = relationship(
    #     "TargetAttributesORM", back_populates="target", cascade="all, delete-orphan"
    # )
    # Теги (many-to-many)
    # tags: Mapped[list[TargetTagORM]] = relationship(
    #     "TargetTagORM", secondary=target_tag_association, back_populates="targets"
    # )
    # Действия, связанные с этим устройством
    # actions: Mapped[list[ActionORM]] = relationship(
    #     "ActionORM", back_populates="target", cascade="all, delete-orphan"
    # )

    # Аудит
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())
    # created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)   # кто создал
    # last_modified_by: Mapped[str | None] = mapped_column(String(64), nullable=True)  # кто изменил

    # Индексы
    __table_args__ = (
        # Индекс для быстрого поиска по assigned_ds
        Index("ix_targets_assigned_ds", assigned_distribution_set_id),
        # Индекс по installed_ds
        Index("ix_targets_installed_ds", installed_distribution_set_id),
    )

