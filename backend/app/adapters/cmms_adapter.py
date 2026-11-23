"""In-process mock CMMS adapter — never writes to a real maintenance system."""

from __future__ import annotations

import uuid

_ISSUED: set[str] = set()


def create_maintenance_notification(title: str, asset_id: str | None, evidence_refs: list[str]) -> dict:
    """Create a demo notification ID and return it. No external call is made."""
    notification_id = f"DEMO-NOTIF-{uuid.uuid4().hex[:8].upper()}"
    _ISSUED.add(notification_id)
    return {
        "notification_id": notification_id,
        "title": title,
        "asset_id": asset_id,
        "evidence_count": len(evidence_refs),
        "system": "mock-cmms",
        "posted_to_real_system": False,
    }


def is_mock() -> bool:
    return True
