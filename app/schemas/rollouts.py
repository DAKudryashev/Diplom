from pydantic import BaseModel, Field
from datetime import datetime


class RolloutGroupBase(BaseModel):
    id: int
    name: str
    status: str
    total_targets: int


class RolloutGroupOut(RolloutGroupBase):
    class Config:
        from_attributes = True




class RolloutBase(BaseModel):
    name: str = Field(..., max_length=128)
    description: str | None = Field(default=None, max_length=512)
    distribution_set_id: int
    target_filter_query: str
    amount_groups: int = Field(..., ge=1)
    success_threshold: int = Field(default=100, ge=0, le=100)
    error_threshold: int = Field(default=0, ge=0, le=100)


class RolloutCreate(RolloutBase):
    pass


class RolloutOut(RolloutBase):
    id: int
    status: str
    total_targets: int
    total_groups: int
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    groups: list[RolloutGroupOut] = []

    class Config:
        from_attributes = True