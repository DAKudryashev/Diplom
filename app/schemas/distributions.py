from pydantic import BaseModel, Field
import uuid
from datetime import datetime

class DistributionCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    version: str = Field(..., min_length=1, max_length=64)


class DistributionOut(BaseModel):
    id: uuid.UUID
    name: str
    version: str
    created_at: datetime