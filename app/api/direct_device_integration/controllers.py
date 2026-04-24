from fastapi import APIRouter, Depends, Response, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.core.security import authenticate_device
from app.core.config import settings

from app.models.target import TargetORM

from app.schemas.ddi import (
    ActionResponse,
    FeedbackRequest,
    ConfirmationRequest,
    ConfirmationStatusResponse,
)

from app.services.action_service import ActionService
from app.services.artifact_storage import StorageFactory


router = APIRouter(
    prefix="/controller",
    tags=["DDI Root Controller"],
)


@router.get(
    "/{controller_id}",
    response_model=ActionResponse | None,
    responses={
        204: {
            "model": None,
            "description": "No actions pending",
        }
    },
)
async def get_next_action(
    controller_id: str,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
) -> ActionResponse | Response:
    """
    Устройство может запросить следующее действие.
    Возвращает действие со статусом PENDING или WAITING_FOR_CONFIRMATION.
    Если действий нет, возвращает 204 No Content.
    """

    service = ActionService(db)

    result = await service.get_next_action_for_controller(
        target=target,
        controller_id=controller_id,
    )

    if result is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return result


@router.get(
    "/{controller_id}/deploymentBase/{action_id}",
    response_model=ActionResponse,
)
async def get_action_details(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
) -> ActionResponse:
    """
    Устройство может обратиться, если локальные данные о выполняемом Action были утеряны.
    """

    service = ActionService(db)

    return await service.get_action_details_for_controller(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )


# ==========================================================
# DOWNLOAD ARTIFACT
# ==========================================================

@router.get(
    "/{controller_id}/software_modules/{software_id}/artifacts/{artifact_id}"
)
async def download_artifact(
    controller_id: str,
    software_id: int,
    artifact_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    """
    Устройство скачивает файлы по этому эндпоинту. Допустимо скачивание, если соответствующее действие имеет
    статусы: pending, running.
    """

    service = ActionService(db)

    artifact = await service.validate_artifact_download(
        target=target,
        controller_id=controller_id,
        software_id=software_id,
        artifact_id=artifact_id,
    )

    storage = StorageFactory.get_storage()

    # Выгрузка
    if settings.STORAGE_KIND == "local":
        file_path = settings.BASE_DIR / artifact.storage_path

        return FileResponse(
            path=file_path,
            filename=artifact.filename,
            media_type="application/octet-stream",
        )

    if settings.STORAGE_KIND == "s3":
        return StreamingResponse(
            storage.get_file_stream(artifact.storage_path),
            media_type="application/octet-stream",
            headers={
                "Content-Disposition":
                    f'attachment; filename="{artifact.filename}"'
            },
        )

    raise RuntimeError("Unexpected STORAGE_KIND")


@router.post(
    "/{controller_id}/deploymentBase/{action_id}/feedback",
    status_code=status.HTTP_200_OK,
)
async def post_feedback(
    controller_id: str,
    action_id: int,
    payload: FeedbackRequest,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    """
    Устройство отправляет фидбек по процессу установки обновления. Допустимые статусы: running,
    finished, error.
    """

    service = ActionService(db)

    await service.process_feedback(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
        payload=payload,
    )

    return {"status": "ok"}


@router.get(
    "/{controller_id}/confirmationBase/{action_id}",
    response_model=ConfirmationStatusResponse,
)
async def get_confirmation_status(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
) -> ConfirmationStatusResponse:
    """
    Устройство получает статусы подтверждения конкретного Action по action_id и controller_id.
    """

    service = ActionService(db)

    return await service.get_confirmation_status(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )


@router.post(
    "/{controller_id}/confirmationBase/{action_id}/feedback",
    status_code=status.HTTP_200_OK,
)
async def post_confirmation_feedback(
    controller_id: str,
    action_id: int,
    payload: ConfirmationRequest,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    """
    Подтверждение (confirmed) или отклонение (denied) действия устройством.
    """

    service = ActionService(db)

    await service.process_confirmation_feedback(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
        payload=payload,
    )

    return {"status": "ok"}


# ==========================================================
# CANCEL ACTION
# ==========================================================

@router.post(
    "/{controller_id}/cancelAction/{action_id}",
    status_code=status.HTTP_200_OK,
)
async def cancel_action_feedback(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db),
):
    """
    Устройство запрашивает отмену действия.
    """

    service = ActionService(db)

    await service.cancel_action(
        target=target,
        controller_id=controller_id,
        action_id=action_id,
    )

    return {"status": "ok"}