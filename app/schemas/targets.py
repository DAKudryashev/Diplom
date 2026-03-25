from pydantic import BaseModel, Field
from datetime import datetime
import uuid


class TargetCreate(BaseModel):
    controller_id: str = Field(..., min_length=1, max_length=128)
    name: str = Field(..., min_length=1, max_length=256)


class TargetOut(BaseModel):
    id: uuid.UUID
    controller_id: str
    name: str
    created_at: datetime
    last_seen_at: datetime | None

    class Config:
        from_attributes = True

class TargetCreated(TargetOut):
    device_token: str = Field(..., description='Returns only once on target creation')