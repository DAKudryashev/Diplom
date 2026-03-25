from pydantic import BaseModel
import uuid
from datetime import datetime


class ArtifactOut(BaseModel):
    id: uuid.UUID
    distribution_id: uuid.UUID
    filename: str
    sha256: str
    size: int
    created_at: datetime