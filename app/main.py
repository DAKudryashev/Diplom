from fastapi import FastAPI

from app.core.config import settings
from app.api.management.targets import router as target_router
from app.api.management.target_types import router as ttype_router
from app.api.management.distribution_sets import router as distr_router
from app.api.management.distribution_types import router as dtypes_router
from app.api.management.artifacts import router as artif_router
from app.api.management.software_modules import router as software_router
from app.api.management.actions import router as actions_router
from app.api.management.software_types import router as stypes_router

from app.api.direct_device_integration.controllers import router as ddi_router


app = FastAPI(app_name=settings.app_name)
app.include_router(target_router)
app.include_router(ttype_router)
app.include_router(actions_router)
app.include_router(distr_router)
app.include_router(dtypes_router)
app.include_router(software_router)
app.include_router(stypes_router)
app.include_router(artif_router)

app.include_router(ddi_router)