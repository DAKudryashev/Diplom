from fastapi import FastAPI

from app.management_app import management_app
from app.ddi_app import ddi_app
from app.core.config import settings

app = FastAPI(title=settings.app_name, description='OTA-update Server based on Python FastAPI.')


@app.get("/")
def root():
    return {
        "message": "OTA Server is running"
    }


app.mount("/management/v1", management_app)
app.mount("/ddi/v1", ddi_app)