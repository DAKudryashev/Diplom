from fastapi import APIRouter, status, HTTPException, Response, File, UploadFile
import uuid
from datetime import datetime, timezone

from app.schemas.distributions import DistributionCreate, DistributionOut
from app.schemas.artifacts import ArtifactOut


router = APIRouter(tags=['Distributions & artifacts'])
distributions = []

# Переделать под БД
@router.post('/distributions', response_model=DistributionOut, status_code=status.HTTP_201_CREATED)
def create_distribution(payload: DistributionCreate) -> DistributionOut:
    distribution = {
        'id': uuid.uuid4(),
        'name': payload.name,
        'version': payload.version,
        'created_at': datetime.now(timezone.utc)
    }
    distributions.append(distribution)
    return DistributionOut(**distribution)

# Переделать под БД
@router.get('/distributions', response_model=list[DistributionOut])
def get_targets() -> list[DistributionOut]:
    res = []
    for distribution in distributions:
        res.append(DistributionOut(**distribution))
    return res

# Переделать под БД
@router.get('/distributions/{distribution_id}', response_model=DistributionOut)
def get_target_by_id(distribution_id: uuid.UUID) -> DistributionOut:
    for distribution in distributions:
        if distribution['id'] == distribution_id:
            return DistributionOut(**distribution)
    raise HTTPException(status_code=404, detail='Distribution not found')

# Переделать под БД
@router.delete('/distributions/{distribution_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_target(distribution_id: uuid.UUID):
    for i, distribution in enumerate(distributions):
        if distribution["id"] == distribution_id:
            distributions.pop(i)
            return Response(status_code=status.HTTP_204_NO_CONTENT)
    raise HTTPException(status_code=404, detail="Distribution not found")

# # Непонятно как хранить файл
# @router.post('/distributions/{distribution_id}/artifacts',
#              response_model=ArtifactOut, status_code=status.HTTP_201_CREATED)
# def upload_artifact(distribution_id: uuid.UUID, file: UploadFile = File(...)) -> ArtifactOut:
#      pass

