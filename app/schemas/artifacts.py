from pydantic import BaseModel, Field
import uuid
from datetime import datetime


class ArtifactOut(BaseModel):
    id: uuid.UUID
    filename: str
    size: int
    sha256: str

    storage_kind: str = 'local'
    storage_path: str

    created_at: datetime

    software_module_id: uuid.UUID | None

    class Config:
        from_attributes = True
