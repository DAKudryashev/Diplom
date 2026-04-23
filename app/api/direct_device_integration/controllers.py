from fastapi import APIRouter, Depends, HTTPException, status, Response
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone

from app.models.target import TargetORM, TargetUpdateStatus
from app.models.action import ActionORM, ActionStatus
from app.models.distribution_set import DistributionSetORM
from app.models.software_module import SoftwareModuleORM
from app.models.artifact import ArtifactORM

from app.schemas.ddi import (ActionResponse, ArtifactLink, DeploymentBase, FeedbackRequest,
                             ConfirmationRequest, ConfirmationStatusResponse)
from app.db.session import get_db
from app.services.artifact_storage import StorageFactory
from app.core.config import settings
from app.core.security import authenticate_device


router = APIRouter(prefix='/controller', tags=['DDI Root Controller'])


@router.get("/{controller_id}", response_model=ActionResponse | None,
            responses={204: {"model": None, "description": "No actions pending"}})
async def get_next_action(controller_id: str,
                          target: TargetORM = Depends(authenticate_device),
                          db: AsyncSession = Depends(get_db)
                          ) -> ActionResponse | None:
    """
    Устройство может запросить следующее действие.
    Возвращает действие со статусом PENDING или WAITING_FOR_CONFIRMATION.
    Если действий нет, возвращает 204 No Content.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Обновление времени последнего опроса
    await db.execute(
        update(TargetORM)
        .where(TargetORM.id == target.id)
        .values(last_target_query_date=datetime.now(timezone.utc))
    )
    await db.commit()

    # Поиск Action для этого Target (сначала WAITING_FOR_CONFIRMATION, потом PENDING)
    statement = (
        select(ActionORM)
        .where(
            ActionORM.target_id == target.id,
            ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.WAITING_FOR_CONFIRMATION])
        )
        .order_by(
            # Сначала ожидающие подтверждения, потом по весу (если есть) и дате создания
            ActionORM.status.desc(),
            ActionORM.weight.asc(),
            ActionORM.created_at.asc()
        )
        .limit(1)
        .options(
            selectinload(ActionORM.distribution_set)
            .selectinload(DistributionSetORM.software_modules)
            .selectinload(SoftwareModuleORM.artifacts),
            selectinload(ActionORM.distribution_set)
            .selectinload(DistributionSetORM.software_modules)
            .selectinload(SoftwareModuleORM.type)
        )
    )
    action = (await db.execute(statement)).scalar_one_or_none()
    if not action:
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    ds = action.distribution_set
    # Список модулей и артефактов
    software_modules = []
    for sm in ds.software_modules:
        artifacts = []
        for artifact in sm.artifacts:
            artifacts.append(ArtifactLink(
                filename=artifact.filename,
                size=artifact.size,
                sha256=artifact.sha256,
                download_url=(f"/ddi/v1/controller/{controller_id}/software_modules/{artifact.software_module.id}"
                              f"/artifacts/{artifact.id}")
            ))
        software_modules.append({
            "name": sm.name,
            "version": sm.version,
            "type": sm.type.name if sm.type else "unknown",
            "artifacts": artifacts
        })

    deployment = DeploymentBase(
        distribution_set_id=ds.id,
        distribution_set_name=ds.name,
        distribution_set_version=ds.version,
        software_modules=software_modules,
        type=action.type.value,
        confirmation_required=action.confirmation_required,
        forcetime=action.forcetime,
        maintenance_window_start=action.maintenance_window_start,
        maintenance_window_duration=action.maintenance_window_duration,
        weight=action.weight
    )

    return ActionResponse(
        action_id=action.id,
        deployment=deployment,
        status=action.status.value
    )


@router.get("/{controller_id}/deploymentBase/{action_id}", response_model=ActionResponse)
async def get_action_details(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
) -> ActionResponse:
    """
    Устройство может обратиться по этому эндпоинту, если данные о выполняемом Action были утеряны.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Action
    stmt = (
        select(ActionORM)
        .where(ActionORM.id == action_id)
        .options(
            selectinload(ActionORM.distribution_set)
            .selectinload(DistributionSetORM.software_modules)
            .selectinload(SoftwareModuleORM.artifacts),
            selectinload(ActionORM.distribution_set)
            .selectinload(DistributionSetORM.software_modules)
            .selectinload(SoftwareModuleORM.type)
        )
    )
    result = await db.execute(stmt)
    action = result.scalar_one_or_none()
    if not action or action.target_id != target.id:
        raise HTTPException(404, "Action not found for this target")

    ds = action.distribution_set
    software_modules = []
    for sm in ds.software_modules:
        artifacts = []
        for artifact in sm.artifacts:
            artifacts.append(ArtifactLink(
                filename=artifact.filename,
                size=artifact.size,
                sha256=artifact.sha256,
                download_url=f"/ddi/v1/controller/{controller_id}/software_modules/{sm.id}/artifacts/{artifact.id}"
            ))
        software_modules.append({
            "name": sm.name,
            "version": sm.version,
            "type": sm.type.name if sm.type else "unknown",
            "artifacts": artifacts
        })

    deployment = DeploymentBase(
        distribution_set_id=ds.id, # type: ignore
        distribution_set_name=ds.name, # type: ignore
        distribution_set_version=ds.version, # type: ignore
        software_modules=software_modules, # type: ignore
        type=action.type.value, # type: ignore
        confirmation_required=action.confirmation_required, # type: ignore
        forcetime=action.forcetime, # type: ignore
        maintenance_window_start=action.maintenance_window_start, # type: ignore
        maintenance_window_duration=action.maintenance_window_duration, # type: ignore
        weight=action.weight # type: ignore
    )

    return ActionResponse(
        action_id=action.id, # type: ignore
        deployment=deployment, # type: ignore
        status=action.status.value # type: ignore
    )


@router.get("/{controller_id}/software_modules/{software_id}/artifacts/{artifact_id}")
async def download_artifact(
    controller_id: str,
    software_id: int,
    artifact_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
):
    """
    Устройство скачивает файлы по этому эндпоинту. Допустимо скачивание, если соответствующее действие имеет
    статусы: pending, running.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Проверка артефакта и его принадлежности к software module
    stmt = (
        select(ArtifactORM)
        .where(ArtifactORM.id == artifact_id)
        .options(selectinload(ArtifactORM.software_module))
    )
    artifact = (await db.execute(stmt)).scalar_one_or_none()
    if not artifact:
        raise HTTPException(404, "Artifact not found")
    if artifact.software_module.id != software_id:
        raise HTTPException(404, "Artifact not found for this software module")

    # Скачивание запрещено, если на устройстве нет назначенного Distribution Set
    if target.assigned_distribution_set_id is None:
        raise HTTPException(403, "No distribution set assigned to this target")

    # Software Module должен входить в назначенный Distribution Set
    ds_stmt = (
        select(DistributionSetORM)
        .where(DistributionSetORM.id == target.assigned_distribution_set_id)
        .options(selectinload(DistributionSetORM.software_modules))
    )
    ds = (await db.execute(ds_stmt)).scalar_one()
    if artifact.software_module not in ds.software_modules:
        raise HTTPException(403, "Software module not part of the assigned distribution set")

    # Для выгрузки должен быть соответствующий активный Action
    active_action_stmt = (
        select(ActionORM)
        .where(
            ActionORM.target_id == target.id,
            ActionORM.distribution_set_id == target.assigned_distribution_set_id,
            ActionORM.status.in_([ActionStatus.PENDING, ActionStatus.RUNNING])
        )
        .limit(1)
    )
    active_action = (await db.execute(active_action_stmt)).scalar_one_or_none()
    if not active_action:
        raise HTTPException(status_code=403, detail="No active action that allows downloading this distribution set")

    # Выгрузка
    storage = StorageFactory.get_storage()
    if settings.STORAGE_KIND == "local":
        file_path = settings.BASE_DIR / artifact.storage_path
        if not file_path.exists():
            raise HTTPException(404, "File not found on disk")
        return FileResponse(
            path=file_path,
            filename=artifact.filename,
            media_type="application/octet-stream"
        )
    elif settings.STORAGE_KIND == "s3":
        return StreamingResponse(
            storage.get_file_stream(artifact.storage_path),
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{artifact.filename}"'}
        )
    else:
        raise HTTPException(500, "Unexpected storage kind")


@router.post("/{controller_id}/deploymentBase/{action_id}/feedback", status_code=status.HTTP_200_OK)
async def post_feedback(
    controller_id: str,
    action_id: int,
    payload: FeedbackRequest,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
):
    """
    Устройство отправляет фидбек по процессу установки обновления. Допустимые статусы: running,
    finished, error.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Action
    action = await db.get(ActionORM, action_id)
    if not action or action.target_id != target.id:
        raise HTTPException(404, "Action not found for this target")

    # Обработка статусов выполнения
    now = datetime.now(timezone.utc)
    if payload.status == "running":
        action.status = ActionStatus.RUNNING
        action.started_at = now
    elif payload.status == "finished":
        action.status = ActionStatus.FINISHED
        action.finished_at = now
        # Обновляем установленный Distribution Set у Target
        target.installed_distribution_set_id = action.distribution_set_id
        target.update_status = TargetUpdateStatus.IN_SYNC
        target.installation_date = now
    elif payload.status == "error":
        action.status = ActionStatus.ERROR
        action.finished_at = now
        target.update_status = TargetUpdateStatus.ERROR
    else:
        raise HTTPException(400, "Invalid status, allowed: running, finished, error")

    # # Сохраняем прогресс или сообщение, если они есть в payload (опционально)
    # if hasattr(payload, 'progress') and payload.progress is not None:
    #     action.progress = payload.progress  # если добавили поле в модель
    # if hasattr(payload, 'message') and payload.message is not None:
    #     action.message = payload.message

    await db.commit()
    return {"status": "ok"}


@router.get("/{controller_id}/confirmationBase/{action_id}", response_model=ConfirmationStatusResponse)
async def get_confirmation_status(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
):
    """
    Устройство получает статусы подтверждения конкретного Action по action_id и controller_id.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Action
    action = await db.get(ActionORM, action_id)
    if not action or action.target_id != target.id:
        raise HTTPException(404, "Action not found for this target")

    return ConfirmationStatusResponse(
        action_id=action.id, # type: ignore
        confirmation_required=action.confirmation_required, # type: ignore
        confirmation_answered=action.confirmation_answered, # type: ignore
        confirmation_result=action.confirmation_result, # type: ignore
        status=action.status.value # type: ignore
    )


@router.post("/{controller_id}/confirmationBase/{action_id}/feedback")
async def post_confirmation_feedback(
    controller_id: str,
    action_id: int,
    payload: ConfirmationRequest,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
):
    """
    Устройство подтверждает или отклоняет Action со статусом WAITING FOR CONFIRMATION. Обрабатываемые статусы:
    confirmed (подтверждено), denied (отклонено).
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    # Action
    action_stmt = select(ActionORM).where(
        ActionORM.id == action_id,
        ActionORM.target_id == target.id
    )
    action = (await db.execute(action_stmt)).scalar_one_or_none()
    if not action:
        raise HTTPException(status_code=404, detail="Action not found for this target")

    # Action статус
    if action.status != ActionStatus.WAITING_FOR_CONFIRMATION:
        raise HTTPException(status_code=409, detail="Action is not waiting for confirmation")


    if payload.confirmation == "confirmed":
        action.status = ActionStatus.PENDING
        action.confirmation_answered = True
        action.confirmation_result = True
    elif payload.confirmation == "denied":
        action.status = ActionStatus.CANCELLED
        action.confirmation_answered = True
        action.confirmation_result = False
        action.finished_at = datetime.now(timezone.utc)
    else:
        raise HTTPException(status_code=400, detail="Invalid confirmation value, use 'confirmed' or 'denied'")

    await db.commit()
    return {"status": "ok"}


@router.post("/{controller_id}/cancelAction/{action_id}", status_code=status.HTTP_200_OK)
async def cancel_action_feedback(
    controller_id: str,
    action_id: int,
    target: TargetORM = Depends(authenticate_device),
    db: AsyncSession = Depends(get_db)
):
    """
    Устройство запрашивает отмену действия.
    """
    # resource hiding
    if target.controller_id != controller_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Controller not found"
        )
    action = await db.get(ActionORM, action_id)
    if not action or action.target_id != target.id:
        raise HTTPException(404, "Action not found for this target")

    if action.status in (ActionStatus.FINISHED, ActionStatus.ERROR, ActionStatus.CANCELLED):
        raise HTTPException(409, f"Action cannot be cancelled in status {action.status.value}")

    action.status = ActionStatus.CANCELLED
    action.finished_at = datetime.now(timezone.utc)

    await db.commit()
    return {"status": "ok"}

