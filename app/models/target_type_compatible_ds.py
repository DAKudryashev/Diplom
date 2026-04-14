from sqlalchemy import Table, Column, Integer, ForeignKey
from app.db.base import Base

target_type_compatible_ds = Table(
    "target_type_compatible_ds",
    Base.metadata,
    Column("target_type_id",
           Integer,
           ForeignKey("target_types.id", ondelete="CASCADE"),
           primary_key=True),
    Column("distribution_type_id",
           Integer,
           ForeignKey("distribution_types.id", ondelete="CASCADE"),
           primary_key=True),
)