from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.core.config import settings


class ArtifactORM(Base):
    __tablename__ = 'artifacts'

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4())
    filename: Mapped[str] = mapped_column(String(512))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64), index=True)

    storage_kind: Mapped[str] = mapped_column(String(16), default='local', server_default='local')
    storage_path: Mapped[str] = mapped_column(String(1024), default=settings.artifacts_dir)
    download_url: Mapped[str] = mapped_column(String(1024))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    software_module_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True),
                                                                 ForeignKey('software_modules.id'),
                                                                 index=True,
                                                                 default=None)

    software_module: Mapped['SoftwareModuleORM'] = relationship(
        "SoftwareModuleORM", back_populates="artifacts"
    )