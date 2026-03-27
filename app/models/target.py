from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class TargetORM(Base):
    __tablename__ = "targets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    controller_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(String(256), nullable=True)

    satus: Mapped[str] = mapped_column(String(16), default='OFFLINE')
    last_poll: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_confirm: Mapped[bool] = mapped_column(Boolean, default=False)
    installed_ds_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('distribution_sets.id', ondelete='SET NULL'),
        nullable=True,
        default=None
    )
    assigned_ds_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('distribution_sets.id', ondelete='SET NULL'),
        nullable=True,
        default=None
    )
    target_type_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey('target_types.id', ondelete='SET NULL'),
        nullable=True,
        default=None
    )

    # Store only token hash (never plaintext token)
    # token_hash: Mapped[str] = mapped_column(String(255))


    # assignments: Mapped[list["Assignment"]] = relationship(back_populates="target")

