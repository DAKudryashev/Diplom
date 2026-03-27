from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class TargetCreate(BaseModel):
    controller_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=256)
    description : str | None = Field(default=None, max_length=256)


class TargetOut(BaseModel):
    # Для внутреннего использования
    id: uuid.UUID
    # Для внешних API
    controller_id: str
    name: str
    description: str | None
    status: str = 'OFFLINE'
    last_poll: datetime | None = None
    created_at: datetime
    last_seen_at: datetime | None
    auto_confirm: bool = False
    installed_ds_id: uuid.UUID | None = None
    assigned_ds_id: uuid.UUID | None = None
    target_type_id: uuid.UUID | None = None
    # token

    class Config:
        from_attributes = True

# class TargetCreated(TargetOut):
#     device_token: str = Field(..., description='Returns only once on target creation')


class TargetTypeCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=256)

class TargetTypeOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str