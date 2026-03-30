from sqlalchemy import Table, Column, ForeignKey
from app.db.base import Base


distribution_set_software_module = Table(
    "distribution_set_software_module",
    Base.metadata,
    Column("distribution_set_id", ForeignKey("distribution_sets.id", ondelete="CASCADE"),
           primary_key=True),
    Column("software_module_id", ForeignKey("software_modules.id", ondelete="CASCADE"),
           primary_key=True),
)