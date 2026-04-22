from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime, timezone

from app.db.session import get_db
from app.models.software_type import SoftwareTypeORM
from app.models.software_module import SoftwareModuleORM

from app.schemas.software_types import SoftwareTypeCreate, SoftwareTypeUpdate, SoftwareTypeOut


router = APIRouter(tags=['Software Module Types'], prefix='/rest/v1/software_type')


@router.post('', response_model=SoftwareTypeOut, status_code=status.HTTP_201_CREATED)
async def create_software_type(payload: SoftwareTypeCreate,
                               db: AsyncSession = Depends(get_db)
                               ) -> SoftwareTypeOut:
    """Создает тип Software Module."""
    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.name==payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='Software Type name already exists')

    software_type = SoftwareTypeORM(
        name=payload.name,
        description=payload.description,
        max_assignments=payload.max_assignments
    )

    db.add(software_type)
    await db.commit()
    await db.refresh(software_type)

    return SoftwareTypeOut.model_validate(software_type)


@router.put('/{software_type_id}', response_model=SoftwareTypeOut, status_code=status.HTTP_200_OK)
async def update_software_type(software_type_id: int,
                               payload: SoftwareTypeUpdate,
                               db: AsyncSession = Depends(get_db)
                               ) -> SoftwareTypeOut:
    """Обновляет параметры типа Software Module по его ID"""
    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.id == software_type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail='Software Type not found')

    # Проверка отсутствия дубликатов имени
    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.name == payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='Software Type name already exists')

    update_data = payload.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(software_type, key, value)
    software_type.updated_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(software_type)

    return SoftwareTypeOut.model_validate(software_type)


@router.get('', response_model=list[SoftwareTypeOut])
async def get_software_types(db: AsyncSession = Depends(get_db)) -> list[SoftwareTypeOut]:
    """Возвращает список типов Software Module."""
    res = await db.execute(select(SoftwareTypeORM).order_by(SoftwareTypeORM.created_at.desc()))
    return [SoftwareTypeOut.model_validate(software_type) for software_type in res.scalars().all()]


@router.get('/{software_type_id}', response_model=SoftwareTypeOut)
async def get_software_type_by_id(software_type_id: int,
                                  db: AsyncSession = Depends(get_db)
                                  ) -> SoftwareTypeOut:
    """Возвращает Software Type по его id."""
    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.id == software_type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail='Software Type not found')

    return SoftwareTypeOut.model_validate(software_type)


@router.delete('/{software_type_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_software_type(software_type_id: int, db: AsyncSession = Depends(get_db)):
    """Удаляет software Set Type."""
    res = await db.execute(select(SoftwareTypeORM).where(SoftwareTypeORM.id == software_type_id))
    software_type = res.scalar_one_or_none()
    if not software_type:
        raise HTTPException(status_code=404, detail='software Type not found')

    statement = (select(SoftwareModuleORM)
                 .where(SoftwareModuleORM.type_id == software_type_id)
                 )
    result = await db.execute(statement)
    if result.first():
        raise HTTPException(409, "Cannot delete Software Type in use")

    await db.delete(software_type)
    await db.commit()