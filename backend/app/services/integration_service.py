"""Integration status projection for the UI (mock by default)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.azure_search_adapter import AzureSearchAdapter
from app.core.config import settings
from app.models import IntegrationStatus
from app.schemas import Integration


def list_integrations(db: Session) -> list[Integration]:
    rows = list(
        db.scalars(select(IntegrationStatus).order_by(IntegrationStatus.key)).all()
    )
    results = [Integration.model_validate(row) for row in rows]

    for item in results:
        if item.key == "azure_openai":
            configured = settings.is_azure_configured
            item.status = "configured" if configured else "not_configured"
            item.kind = "real" if configured else "optional"
            item.details = {
                "deployment": settings.azure_openai_deployment or "",
                "configured": configured,
                "mode": settings.mode,
            }
        elif item.key == "azure_search":
            configured = AzureSearchAdapter().configured
            item.status = "configured" if configured else "not_configured"
            item.kind = "real" if configured else "optional"
            item.details = {
                "index": settings.azure_search_index or "",
                "configured": configured,
                "note": "Optional adapter; local FTS5 retrieval is always available.",
            }
        elif item.key == "object_storage":
            item.status = "local"
            item.kind = "local"
            item.details = {
                "path": str(settings.uploads_dir),
                "provider": "local-filesystem",
            }
    return results
