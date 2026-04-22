from fastapi import FastAPI

from app.api.direct_device_integration import controllers
from app.core.openapi_tags import ddi_tags


ddi_app = FastAPI(
    title="Direct Device Integration API",
    description="The Direct Device Integration (DDI) API provides a way to devices to interact with application.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=ddi_tags
)

ddi_app.include_router(controllers.router)