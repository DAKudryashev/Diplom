from pydantic import BaseModel, Field
from datetime import datetime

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
    id: int
    name: str
    version: str
    description: str | None
    locked: bool = False
    deleted: bool = False
    created_at: datetime
    created_by: str
    updated_at: datetime | None = None

    distribution_type_id: int | None = None

    class Config:
        from_attributes = True


class DistributionSetOut(DistributionSetCreated):
    software_modules: list[SoftwareModuleCreated] = []


class AssignedSMPut(BaseModel):
    software_module_id: int


class DistributionMetadataCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=255)
    value: str = Field(..., min_length=1, max_length=1024)


class DistributionMetadataUpdate(BaseModel):
    value: str = Field(..., min_length=1, max_length=255)


class DistributionMetadataOut(BaseModel):
    id: int
    key: str
    value: str
    distribution_id: int

    class Config:
        from_attributes = True


class AssignedDSType(BaseModel):
    distribution_type_id: int

