from sqlalchemy import Table, Column, Integer, ForeignKey, Boolean
from app.db.base import Base

distribution_type_software_type = Table(
    "distribution_type_software_type",
    Base.metadata,
    Column("distribution_set_type_id", Integer, ForeignKey("distribution_types.id"), primary_key=True),
    Column("software_module_type_id", Integer, ForeignKey("software_types.id"), primary_key=True),
    Column("is_mandatory", Boolean, nullable=False, default=False)
)