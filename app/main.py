from fastapi import FastAPI

from app.core.config import app_name
from app.api.management.targets import router as mngmnt_router
from app.api.management.distributions import router as distr_router
from app.api.management.target_types import router as ttype_router

app = FastAPI(app_name=app_name)
app.include_router(mngmnt_router)
app.include_router(distr_router)
app.include_router(ttype_router)

