from pydantic import BaseModel, Field
from datetime import datetime

from app.core.config import settings

class ArtifactOut(BaseModel):
    id: int
    filename: str
    size: int
    sha256: str

    storage_kind: str = settings.STORAGE_KIND
    storage_path: str
    download_url: str = Field(..., min_length=3, max_length=1024)

    created_at: datetime
    created_by: str

    software_module_id: int | None

    class Config:
        from_attributes = True
