from sqlalchemy import String, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base


class DistributionSetMetadataORM(Base):
    __tablename__ = "distribution_metadata"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(255), nullable=False)  # Ключ метаданных
    value: Mapped[str] = mapped_column(String(1024), nullable=True)  # Значение метаданных

    # Внешний ключ, связывающий metadata с конкретным Distribution Set
    distribution_id: Mapped[int] = mapped_column(Integer, ForeignKey("distribution_sets.id"), nullable=False)

    # Определяем отношение "многие к одному" с таблицей distribution_sets
    distribution = relationship("DistributionSetORM", back_populates="distribution_metadata")