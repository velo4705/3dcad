"""Integration status endpoint."""

from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas import Integration
from app.services import integration_service

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("", response_model=list[Integration])
def list_integrations(db: DbSession) -> list[Integration]:
    return integration_service.list_integrations(db)
