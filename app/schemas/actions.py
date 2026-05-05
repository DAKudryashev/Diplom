from pydantic import BaseModel
from enum import Enum
import uuid
from datetime import datetime


class ActionStatus(str, Enum):
    PENDING = "pending" # Создано, готово к выполнению
    WAITING_FOR_CONFIRMATION = "waiting_for_confirmation" # Ожидает ответа оператора
    RUNNING = "running" # Устройство начало установку
    FINISHED = "finished" # Конечное состояние
    ERROR = "error" # Конечное состояние
    CANCELLED = "cancelled" # Конечное состояние


class ActionType(str, Enum):
    SOFT = "soft" # Устройство может отложить выполнения
    FORCED = "forced" # Устройство обязано выполнить как можно скорее

class ActionOut(BaseModel):
    id: int
    target_id: uuid.UUID
    distribution_set_id: int
    rollout_group_id: int | None = None

    status: ActionStatus
    type: ActionType

    confirmation_required: bool
    confirmation_answered: bool
    confirmation_result: bool | None
    forcetime: datetime | None

    maintenance_window_start: datetime | None
    maintenance_window_duration: int | None # seconds

    weight: int

    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None

    progress: int | None = None
    message: str | None = None
    last_feedback_at: datetime | None = None

    class Config:
        from_attributes = True

class ActionStatusOut(BaseModel):
    action_status: ActionStatus