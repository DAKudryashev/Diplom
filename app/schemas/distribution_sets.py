from pydantic import BaseModel, Field
from datetime import datetime
import uuid

from app.schemas.software_modules import SoftwareModuleCreated


class DistributionSetCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=256)
    version: str = Field(..., min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)


class DistributionSetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=256)
    version: str | None = Field(default=None, min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=256)


class DistributionSetCreated(BaseModel):
    id: uuid.UUID
    version: str
    description: str | None
    locked: bool = False
    deleted: bool = False
    created_at: datetime
    updated_at: datetime | None = None

    class Config:
        from_attributes = True


class DistributionSetOut(DistributionSetCreated):
    software_modules: list[SoftwareModuleCreated] = []


class AssignedSMPut(BaseModel):
    software_module_id: uuid.UUID