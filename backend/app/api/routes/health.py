"""Health / configuration probe."""

from fastapi import APIRouter

from app.core.config import settings
from app.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health() -> Health:
    return Health(
        status="ok",
        app=settings.app_name,
        version=settings.version,
        mode=settings.mode,
    )
