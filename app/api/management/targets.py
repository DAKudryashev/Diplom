from fastapi import APIRouter, status, HTTPException, Response, Depends
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.schemas.targets import TargetCreate, TargetCreated, TargetOut
from app.core.security import generate_device_token, hash_token
from app.db.database import get_db
from app.models import Target

router = APIRouter(tags=['Targets'])

targets = []


@router.post('/targets', response_model=TargetCreated, status_code=status.HTTP_201_CREATED)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)) -> TargetCreated:
    """Создание девайса"""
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

    # Добавление в БД
    db.add(target)
    await db.commit()
    await db.refresh(target)

    return TargetCreated.model_validate({**TargetOut.model_validate(target).model_dump(), "device_token": token})


@router.get('/targets', response_model=list[TargetOut])
async def get_targets(db: AsyncSession = Depends(get_db)) -> list[TargetOut]:
    """Возвращение списка всех девайсов в порядке создания"""
    res = await db.execute(select(Target).order_by(Target.created_at.desc()))
    return [TargetOut.model_validate(x) for x in res.scalars().all()]


@router.get('/targets/{target_id}', response_model=TargetOut)
async def get_target_by_id(target_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> TargetOut:
    """Получение девайса по ID"""
    res = await db.execute(select(Target).where(Target.id==target_id))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail='Target not found')
    return TargetOut.model_validate(target)


@router.delete('/targets/{target_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(target_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    """Удаление девайса по ID"""
    res = await db.execute(select(Target).where(Target.id==target_id))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    await db.delete(target)
    await db.commit()