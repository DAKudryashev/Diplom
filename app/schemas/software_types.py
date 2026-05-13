from pydantic import BaseModel, Field
from datetime import datetime


class SoftwareTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)
    max_assignments: int | None = None # На один DS


class SoftwareTypeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class SoftwareTypeOut(BaseModel):
    id: int
    name: str
    description: str | None

    created_at: datetime
    created_by: str
    updated_at: datetime | None
    max_assignments: int | None

    class Config:
        from_attributes = True