from pydantic import BaseModel, Field
from datetime import datetime


class ArtifactLink(BaseModel):
    filename: str
    size: int
    sha256: str
    download_url: str


class SoftwareModuleDDI(BaseModel):
    name: str
    version: str
    type: str
    artifacts: list[ArtifactLink]


class DeploymentBase(BaseModel):
    distribution_set_id: int
    distribution_set_name: str
    distribution_set_version: str
    software_modules: list[SoftwareModuleDDI]
    type: str  # soft / forced
    confirmation_required: bool
    forcetime: datetime | None = None
    maintenance_window_start: datetime | None = None
    maintenance_window_duration: int | None = None
    weight: int = 1000


class ActionResponse(BaseModel):
    action_id: int
    deployment: DeploymentBase
    status: str


class FeedbackRequest(BaseModel):
    status: str  # running, finished, error
    message: str | None = None
    progress: int | None = Field(default=None, ge=0, le=100, description="success %")


class ConfirmationRequest(BaseModel):
    confirmation: str  # "confirmed" or "denied"


class ConfirmationStatusResponse(BaseModel):
    action_id: int
    confirmation_required: bool
    confirmation_answered: bool
    confirmation_result: bool | None
    status: str  # статус действия: WAITING_FOR_CONFIRMATION, PENDING, CANCELLED...