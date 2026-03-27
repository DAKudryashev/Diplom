from fastapi import APIRouter, status, HTTPException, Response, File, UploadFile, Depends
import uuid
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.schemas.distribution_sets import DistributionSetCreate, DistributionSetOut
from app.models.distribution_set import DistributionSetORM
from app.db.session import get_db


router = APIRouter(tags=['Distributions & artifacts'])


@router.post('/distributions', response_model=DistributionSetOut, status_code=status.HTTP_201_CREATED)
async def create_distribution(payload: DistributionSetCreate, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    res = await db.execute(select(DistributionSetORM).where(DistributionSetORM.name==payload.name))
    if res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail='distribution name is already exists')

    distribution = DistributionSetORM(
        name=payload.name,
        version=payload.version,
        description=payload.description
    )

    db.add(distribution)
    await db.commit()
    await db.refresh(distribution)

    return DistributionSetOut.model_validate(distribution)


@router.get('/distributions', response_model=list[DistributionSetOut])
async def get_distributions(db: AsyncSession = Depends(get_db)) -> list[DistributionSetOut]:
    res = await db.execute(select(DistributionSetORM).order_by(DistributionSetORM.created_at.desc()))
    return [DistributionSetOut.model_validate(distribution) for distribution in res.scalars().all()]


@router.get('/distributions/{distribution_id}', response_model=DistributionSetOut)
async def get_distribution_by_id(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> DistributionSetOut:
    res = await db.execute(select(DistributionSetORM).where(DistributionSetORM.id==distribution_id))
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')
    return DistributionSetOut.model_validate(distribution)


@router.delete('/distributions/{distribution_id}', status_code=status.HTTP_204_NO_CONTENT)
async def delete_target(distribution_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    res = await db.execute(select(DistributionSetORM).where(DistributionSetORM.id==distribution_id))
    distribution = res.scalar_one_or_none()
    if not distribution:
        raise HTTPException(status_code=404, detail='Distribution not found')

    await db.delete(distribution)
    await db.commit()


# # # Непонятно как хранить файл
# # @router.post('/distributions/{distribution_id}/artifacts',
# #              response_model=ArtifactOut, status_code=status.HTTP_201_CREATED)
# # def upload_artifact(distribution_id: uuid.UUID, file: UploadFile = File(...)) -> ArtifactOut:
# #      pass

