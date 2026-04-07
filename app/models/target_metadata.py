from sqlalchemy import Column, String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class TargetMetadataORM(Base):
    __tablename__ = "target_metadata"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)  # Ключ метаданных
    value: Mapped[str] = mapped_column(String(1024), nullable=True)  # Значение метаданных

    # Внешний ключ, связывающий metadata с конкретным устройством
    target_controller_id: Mapped[str] = mapped_column(String(128), ForeignKey("targets.controller_id"), nullable=False)

    # Определяем отношение "многие к одному" с таблицей targets
    target = relationship("TargetORM", back_populates="target_metadata")