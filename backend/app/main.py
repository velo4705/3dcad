"""FastAPI application entry point for the MFG VisualIQ backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    asset_jobs,
    assets,
    conversion,
    copilot,
    dashboard,
    health,
    integrations,
    knowledge,
    photogrammetry,
    work_orders,
)
from app.core.config import settings
from app.db.init_db import initialize_and_seed
from app.schemas import Health

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize the local datastore and seed demo data on every startup (idempotent)."""
    initialize_and_seed()
    yield


app = FastAPI(
    title="MFG VisualIQ API",
    description="Manufacturing Visual Intelligence Accelerator — offline demo backend.",
    version=settings.version,
    lifespan=lifespan,
)

@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: object, exc: Exception) -> JSONResponse:
    """Return a readable error instead of Vercel's opaque 500."""
    return JSONResponse(
        status_code=500,
        content={"detail": f"Unhandled {type(exc).__name__}: {exc}"},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (
    health,
    dashboard,
    assets,
    asset_jobs,
    conversion,
    knowledge,
    photogrammetry,
    copilot,
    work_orders,
    integrations,
):
    app.include_router(module.router, prefix=API_PREFIX)


@app.get("/health", response_model=Health, include_in_schema=False)
def root_health() -> Health:
    """Unprefixed alias for container/platform probes."""
    return Health(
        status="ok", app=settings.app_name, version=settings.version, mode=settings.mode
    )


@app.get(API_PREFIX, include_in_schema=False)
def api_root() -> dict[str, str]:
    return {"app": settings.app_name, "version": settings.version, "docs": "/docs"}
