from pydantic import BaseModel, Field
from datetime import datetime

from app.schemas.software_types import SoftwareTypeOut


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
    created_by: str
    updated_at: datetime | None

    class Config:
        from_attributes = True


class SoftwareModuleTypeLink(BaseModel):
    software_module_type_id: int
    is_mandatory: bool = False


class LinkRequest(BaseModel):
    links: list[SoftwareModuleTypeLink]


class SoftwareTypeWithMandatoryOut(SoftwareTypeOut):
    is_mandatory: bool