from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.management import (targets,target_types, distribution_sets, distribution_types,
                                artifacts, software_modules, actions, software_types, rollouts, auth)
from app.core.openapi_tags import management_tags

management_app = FastAPI(
    title="Management API",
    description="The Management API provides access to the management features (for devices, deployment, and other).",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    openapi_tags=management_tags
)

management_app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

management_app.include_router(targets.router)
management_app.include_router(target_types.router)
management_app.include_router(rollouts.router)
management_app.include_router(actions.router)
management_app.include_router(distribution_sets.router)
management_app.include_router(distribution_types.router)
management_app.include_router(software_modules.router)
management_app.include_router(software_types.router)
management_app.include_router(artifacts.router)
management_app.include_router(auth.router)

