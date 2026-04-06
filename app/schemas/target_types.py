from pydantic import BaseModel, Field
import uuid
from datetime import datetime


class TargetTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class TargetTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class TargetTypeCreated(BaseModel):
    pass


class TargetTypeOut(BaseModel):
    id: int
    name: str
    description: str | None
    locked: bool

    created_at: datetime
    updated_at: datetime | None

    class Config:
        from_attributes = True