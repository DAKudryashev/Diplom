from pydantic import BaseModel, Field, field_validator
from enum import Enum
from datetime import datetime
import uuid
import re


class TargetUpdateStatus(str, Enum):
    UNKNOWN = "unknown"
    REGISTERED = "registered"
    IN_SYNC = "in_sync"
    PENDING = "pending"
    ERROR = "error"


class TargetCreate(BaseModel):
    controller_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=256)
    description : str | None = Field(default=None, max_length=512)
    security_token: str | None = Field(None, min_length=43, max_length=43)

    @field_validator("security_token")
    @classmethod
    def validate_security_token(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.fullmatch(r"^[A-Za-z0-9_-]+$", v):
            raise ValueError("Token must contain only URL-safe base64 characters (A-Z, a-z, 0-9, -, _)")
        return v


class TargetUpdate(BaseModel):
    controller_id: str | None = Field(default=None, min_length=1, max_length=128)
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=512)


class TargetOut(BaseModel):
    # Для внутреннего использования
    id: uuid.UUID
    # Для внешних API
    controller_id: str

    name: str

    description: str | None
    address: str | None = Field(default=None, max_length=256, description="Last seen IP address")

    deleted: bool = False
    auto_confirm: bool = False

    update_status: TargetUpdateStatus
    last_target_query_date: datetime | None = None
    installation_date: datetime | None = None

    target_type_id: int | None = None

    assigned_distribution_set_id: int | None = None
    installed_distribution_set_id: int | None = None

    created_at: datetime
    created_by: str
    updated_at: datetime | None = None

    class Config:
        from_attributes = True


class TargetCreated(TargetOut):
    security_token: str | None = Field(None, max_length=255, description="Auth token for devices")


class AutoconfirmStatus(BaseModel):
    auto_confirm: bool


class TargetAutoconfirm(BaseModel):
    controller_id: str
    auto_confirm: bool


class AssignedDSPut(BaseModel):
    distribution_id: int
    forcetime: datetime | None = None
    maintenance_window_start: datetime | None = None
    maintenance_window_duration: int | None = Field(None, ge=0, description="Counted in seconds")


class AssignedTType(BaseModel):
    target_type_id: int


class TargetMetadataCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=255)
    value: str = Field(..., min_length=1, max_length=1024)


class TargetMetadataUpdate(BaseModel):
    value: str = Field(..., min_length=1, max_length=255)


class TargetMetadataOut(BaseModel):
    id: int
    key: str
    value: str
    target_controller_id: str

    class Config:
        from_attributes = True

