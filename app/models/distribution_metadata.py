from sqlalchemy import String, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class TargetMetadataORM(Base):
    __tablename__ = "distribution_metadata"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)  # Ключ метаданных
    value: Mapped[str] = mapped_column(String(1024), nullable=True)  # Значение метаданных

    # Внешний ключ, связывающий metadata с конкретным устройством
    distribution_id: Mapped[str] = mapped_column(String(128), ForeignKey("distribution.id"), nullable=False)

    # Определяем отношение "многие к одному" с таблицей targets
    distribution = relationship("DistributionSetORM", back_populates="target_metadata")