from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime
import uuid

from app.schemas.artifacts import ArtifactOut


class SoftwareModuleType(str, Enum):
    FIRMWARE = "firmware"
    SOFTWARE = "software"


class SoftwareModuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    version: str = Field(..., min_length=1, max_length=64)
    type: SoftwareModuleType
    description: str | None = Field(default=None, max_length=256)


class SoftwareModuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    version: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)


class SoftwareModuleCreated(BaseModel):
    id: uuid.UUID
    name: str
    version: str
    type: SoftwareModuleType
    description: str | None = None

    locked: bool = False
    created_at: datetime
    updated_at: datetime | None = None
    artifacts_count: int = 0

    class Config:
        from_attributes = True


class SoftwareModuleOut(SoftwareModuleCreated):
    artifacts: list[ArtifactOut] = []