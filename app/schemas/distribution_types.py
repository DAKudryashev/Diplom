from pydantic import BaseModel, Field
from datetime import datetime


class DistributionTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class DistributionTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class DistributionTypeOut(BaseModel):
    id: int
    name: str
    description: str | None
    locked: bool

    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True