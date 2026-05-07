from fastapi import APIRouter, Depends, Response, status, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.core.security import authenticate_device

from app.models.target import TargetORM

from app.schemas.ddi import (
    ActionResponse,
    FeedbackRequest,
    ConfirmationRequest,
    ConfirmationStatusResponse,
)

from app.services.action_service import ActionService
from app.services.artifact_service import ArtifactService

from app.tasks.rollout_tasks import enqueue_next_group_by_group_id

from app.api.responses import FORBIDDEN, UNAUTHORIZED, NOT_FOUND, INTERNAL_ERROR


router = APIRouter(
    prefix="/controller",
    tags=["DDI Root Controller"],
)


def get_service(db: AsyncSession = Depends(get_db)) -> ActionService:
    return ActionService(db)


def get_artifact_service(db: AsyncSession = Depends(get_db)) -> ArtifactService:
    return ArtifactService(db)


@router.get(
    "/{controller_id}",
    response_model=ActionResponse | None,
    responses={
        status.HTTP_200_OK: {
            "description": "Action deployment"
        },
        status.HTTP_204_NO_CONTENT: {
            "model": None,
            "description": "No actions pending",
        },
        **UNAUTHORIZED,
        **NOT_FOUND
    }
)
async def get_next_action(
    controller_id: str,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
) -> ActionResponse | Response:
    """
    Устройство может запросить следующее действие.
    Возвращает действие со статусом PENDING или WAITING_FOR_CONFIRMATION.
    Если действий нет, возвращает 204 No Content.
    """

    result = await service.get_next_action_for_controller(
        target=target,
        controller_id=controller_id,
    )

    if result is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return result


@router.get(
    "/{controller_id}/deployment_base/{action_id}",
    response_model=ActionResponse,
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND
    }
)
async def get_action_details(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
) -> ActionResponse:
    """
    Устройство может обратиться, если локальные данные о выполняемом Action были утеряны.
    """

    return await service.get_action_details_for_controller(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )


@router.get(
    "/{controller_id}/software_modules/{software_id}/artifacts/{artifact_id}",
    responses={
        200: {"description": "Artifact file stream"},
        **UNAUTHORIZED,
        **FORBIDDEN,
        **NOT_FOUND,
        **INTERNAL_ERROR
    }
)
async def download_artifact(
    controller_id: str,
    software_id: int,
    artifact_id: int,
    target: TargetORM = Depends(authenticate_device),
    service: ArtifactService = Depends(get_artifact_service)
):
    """
    Устройство скачивает файлы по этому эндпоинту. Допустимо скачивание, если соответствующее действие имеет
    статусы: pending, running.
    """

    return await service.download_artifact_package_for_controller(
        target=target,
        controller_id=controller_id,
        software_id=software_id,
        artifact_id=artifact_id,
    )


@router.post(
    "/{controller_id}/deployment_base/{action_id}/feedback",
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {"description": "Feedback accepted"},
        status.HTTP_400_BAD_REQUEST: {"description": "Invalid status value"},
        **UNAUTHORIZED,
        **NOT_FOUND
    }
)
async def post_feedback(
    controller_id: str,
    action_id: int,
    payload: FeedbackRequest,
    background_tasks: BackgroundTasks,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
):
    """
    Устройство отправляет фидбек по процессу установки обновления. Допустимые статусы: running,
    finished, error.
    """

    group_id = await service.process_feedback(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
        payload=payload,
    )

    if group_id is not None:
        background_tasks.add_task(enqueue_next_group_by_group_id, group_id)

    return {"status": "ok"}


@router.get(
    "/{controller_id}/confirmation_base/{action_id}",
    response_model=ConfirmationStatusResponse,
    responses={
        **UNAUTHORIZED,
        **NOT_FOUND
    }
)
async def get_confirmation_status(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
) -> ConfirmationStatusResponse:
    """
    Устройство получает статусы подтверждения конкретного Action по action_id и controller_id.
    """

    return await service.get_confirmation_status(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )


@router.post(
    "/{controller_id}/confirmation_base/{action_id}/feedback",
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {"description": "Confirmation accepted"},
        status.HTTP_400_BAD_REQUEST: {"description": "Invalid confirmation value"},
        **UNAUTHORIZED,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Action is not waiting for confirmation"}
    }
)
async def post_confirmation_feedback(
    controller_id: str,
    action_id: int,
    payload: ConfirmationRequest,
    background_tasks: BackgroundTasks,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
):
    """
    Подтверждение (confirmed) или отклонение (denied) действия устройством.
    """

    group_id = await service.process_confirmation_feedback(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
        payload=payload,
    )

    if group_id is not None:
        background_tasks.add_task(enqueue_next_group_by_group_id, group_id)

    return {"status": "ok"}


@router.post(
    "/{controller_id}/cancel_action/{action_id}",
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_200_OK: {"description": "Action cancelled"},
        **UNAUTHORIZED,
        **NOT_FOUND,
        status.HTTP_409_CONFLICT: {"description": "Action cannot be cancelled in current status"}
    }
)
async def cancel_action_feedback(
    controller_id: str,
    action_id: int,
    background_tasks: BackgroundTasks,
    target: TargetORM = Depends(authenticate_device),
    service: ActionService = Depends(get_service)
):
    """
    Устройство запрашивает отмену действия.
    """

    group_id = await service.cancel_action(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )

    if group_id is not None:
        background_tasks.add_task(enqueue_next_group_by_group_id, group_id)

    return {"status": "ok"}