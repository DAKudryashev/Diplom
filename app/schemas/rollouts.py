from pydantic import BaseModel, Field
from datetime import datetime

from app.models.rollout import RolloutStatus
from app.models.rollout_group import RolloutGroupStatus


# --Rollout Groups--

class RolloutGroupOut(BaseModel):
    id: int
    rollout_id: int

    name: str
    group_index: int

    status: RolloutGroupStatus = RolloutGroupStatus.CREATING
    total_targets: int

    success_count: int
    error_count: int
    cancelled_count: int

    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    class Config:
        from_attributes = True
        use_enum_values = True


# --Rollouts--

class RolloutCreate(BaseModel):
    name: str = Field(..., max_length=128)
    description: str | None = Field(None, max_length=512)

    distribution_set_id: int

    target_filter_query: str

    amount_groups: int = Field(..., ge=1)
    group_size: int | None = Field(None, ge=1)

    success_threshold: int = Field(100, ge=0, le=100)
    error_threshold: int = Field(0, ge=0, le=100)

    forcetime: datetime | None = None
    maintenance_window_start: datetime | None = None
    maintenance_window_duration: int | None = Field(None, ge=0, description="Counted in seconds")


class RolloutUpdate(BaseModel):
    name: str = Field(..., max_length=128)
    description: str | None = Field(None, max_length=512)


class RolloutCreated(RolloutCreate):
    id: int
    status: RolloutStatus = RolloutStatus.CREATING
    created_at: datetime
    created_by: str
    started_at: datetime | None = None
    finished_at: datetime | None = None

    class Config:
        from_attributes = True
        use_enum_values = True


class RolloutOut(RolloutCreated):
    total_targets: int
    total_groups: int
    groups: list[RolloutGroupOut] = []

