from fastapi import APIRouter, status, HTTPException, Response, Depends
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.targets import TargetCreate, TargetCreated, TargetOut
from app.core.security import generate_device_token, hash_token
from app.db.database import get_db
from app.models import Target

router = APIRouter(tags=['Targets'])

targets = []


@router.post('/targets', response_model=TargetCreated, status_code=status.HTTP_201_CREATED)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    # Проверка: существует ли устройство с таким controller_id
    res = await db.execute(select(Target).where(Target.controller_id==payload.controller_id))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='controller_id already exists')

    # Создание устройства
    token = generate_device_token()
    target = Target(
        controller_id = payload.controller_id,
        name=payload.name,
        token_hash=hash_token(token)
    )

    # Добавления в БД
    db.add(target)
    await db.commit()
    await db.refresh(target)

    return TargetCreated.model_validate({**TargetOut.model_validate(target).model_dump(), "device_token": token})

# Переделать под БД
@router.get('/targets', response_model=list[TargetOut])
def get_targets() -> list[TargetOut]:
    res = []
    for target in targets:
        res.append(TargetOut(
            id=target['id'],
            controller_id=target['controller_id'],
            name=target['name']
        ))
    return res

# Переделать под БД
@router.get('/targets/{target_id}', response_model=TargetOut)
def get_target_by_id(target_id: uuid.UUID) -> TargetOut:
    for target in targets:
        if target['id'] == target_id:
            return TargetOut(
                id=target['id'],
                controller_id=target['controller_id'],
                name=target['name']
            )
    raise HTTPException(status_code=404, detail='Target not found')

# Переделать под БД
@router.delete('/targets/{target_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_target(target_id: uuid.UUID):
    for i, target in enumerate(targets):
        if target["id"] == target_id:
            targets.pop(i)
            return Response(status_code=status.HTTP_204_NO_CONTENT)
    raise HTTPException(status_code=404, detail="Target not found")