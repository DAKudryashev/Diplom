from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.target_types import TargetTypeOut, TargetTypeCreate
from app.models.target_type import TargetTypeORM
from app.db.session import get_db


router = APIRouter(tags=['Target Types'])

@router.post('/target_types', response_model=TargetTypeOut, status_code=status.HTTP_201_CREATED)
async def create_target_type(payload: TargetTypeCreate, db: AsyncSession = Depends(get_db)) -> TargetTypeOut:
    """Создание типа девайса"""
    res = await db.execute(select(TargetTypeORM).where(TargetTypeORM.name==payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='target type name already exists')

    target_type = TargetTypeORM(
        name=payload.name,
        description=payload.description
    )

    db.add(target_type)
    await db.commit()
    await db.refresh(target_type)

    return TargetTypeOut.model_validate(target_type)


@router.get('/target_types', response_model=list[TargetTypeOut])
async def get_target_types(db: AsyncSession = Depends(get_db)) -> list[TargetTypeOut]:
    """Получить список типов девайсов"""
    res = await db.execute(select(TargetTypeORM))
    return [TargetTypeOut.model_validate(target_type) for target_type in res.scalars().all()]


# @router.delete('/target_type', status_code=status.HTTP_204_NO_CONTENT):
# async def delete_target_type(db: AsyncSession = Depends(get_db)):
#     pass