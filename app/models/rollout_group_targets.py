from sqlalchemy import Table, Column, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from app.db.base import Base


rollout_group_targets = Table(
    "rollout_group_targets",
    Base.metadata,
    Column("rollout_group_id", Integer, ForeignKey("rollout_groups.id", ondelete="CASCADE"), primary_key=True),
    Column("target_id", UUID(as_uuid=True), ForeignKey("targets.id", ondelete="CASCADE"), primary_key=True),
)