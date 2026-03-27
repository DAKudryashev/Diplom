from fastapi import APIRouter, status, HTTPException, Response, Depends
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.targets import TargetCreate, TargetOut #, TargetCreated
from app.db.database import get_db
from app.models.target import TargetORM

router = APIRouter(tags=['Targets'])


@router.post('/targets', response_model=TargetOut, status_code=status.HTTP_201_CREATED)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)) -> TargetOut:
    """Создание девайса"""
    # Проверка: существует ли устройство с таким controller_id
    res = await db.execute(select(TargetORM).where(TargetORM.controller_id==payload.controller_id))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='controller_id already exists')

    # Создание устройства
    target = TargetORM(
        controller_id = payload.controller_id,
        name=payload.name,
        description=payload.description
    )

    # Добавление в БД
    db.add(target)
    await db.commit()
    await db.refresh(target)

    return TargetOut.model_validate(target)


@router.get('/targets', response_model=list[TargetOut])
async def get_targets(db: AsyncSession = Depends(get_db)) -> list[TargetOut]:
    """Возвращение списка всех девайсов в порядке создания"""
    res = await db.execute(select(TargetORM).order_by(TargetORM.created_at.desc()))
    return [TargetOut.model_validate(x) for x in res.scalars().all()]


@router.get('/targets/{controller_id}', response_model=TargetOut)
async def get_target_by_id(controller_id: str, db: AsyncSession = Depends(get_db)) -> TargetOut:
    """Получение девайса по controller_ID"""
    res = await db.execute(select(TargetORM).where(TargetORM.controller_id==controller_id))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail='Target not found')
    return TargetOut.model_validate(target)


@router.delete('/targets/{controller_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(controller_id: str, db: AsyncSession = Depends(get_db)):
    """Удаление девайса по controller_ID"""
    res = await db.execute(select(TargetORM).where(TargetORM.controller_id==controller_id))
    target = res.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found")

    await db.delete(target)
    await db.commit()