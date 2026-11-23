"""Dashboard aggregates."""

from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas import Dashboard
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("", response_model=Dashboard)
def get_dashboard(db: DbSession) -> Dashboard:
    return dashboard_service.get_dashboard(db)
