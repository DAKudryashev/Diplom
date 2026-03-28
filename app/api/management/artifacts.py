import uuid

from fastapi import APIRouter, status, UploadFile, File, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.artifacts import ArtifactOut
from app.models.artifact import ArtifactORM
from app.db.session import get_db
from app.services.artifact_storage import ArtifactStorage


router = APIRouter(tags=['Download Artifacts'])

# @router.get('/software_modules/{software_id}/artifacts/{artifact_id}/download')