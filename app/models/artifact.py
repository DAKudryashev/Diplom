from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, String, Integer, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ArtifactORM(Base):
    __tablename__ = 'artifacts'

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(512))
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64), index=True)

    storage_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    download_url: Mapped[str] = mapped_column(String(1024), nullable=False)

    signature_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    signature_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)

    software_module_id: Mapped[int | None] = mapped_column(Integer,
                                                           ForeignKey('software_modules.id'),
                                                           index=True,
                                                           default=None)

    software_module: Mapped['SoftwareModuleORM'] = relationship(
        "SoftwareModuleORM", back_populates="artifacts"
    )