from pydantic import BaseModel, Field
from datetime import datetime

from app.schemas.artifacts import ArtifactOut


class SoftwareModuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    version: str = Field(..., min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)


class SoftwareModuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    version: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)


class SoftwareModuleCreated(BaseModel):
    id: int
    name: str
    version: str
    type_id: int | None = None
    description: str | None = None

    locked: bool = False
    created_at: datetime
    created_by: str
    updated_at: datetime | None = None
    artifacts_count: int = 0

    class Config:
        from_attributes = True


class SoftwareModuleOut(SoftwareModuleCreated):
    artifacts: list[ArtifactOut] = []


class AssignedSoftwareType(BaseModel):
    software_type_id: int