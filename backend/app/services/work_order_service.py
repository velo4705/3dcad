"""Work-order state machine: draft → pending_approval → approved / rejected."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import WorkOrder, WorkOrderHistory, utcnow
from app.schemas import WorkOrderCreate, WorkOrderUpdate

ALLOWED_PRIORITIES = {"Low", "Medium", "High", "Critical"}
EDITABLE_FIELDS = {
    "title",
    "description",
    "asset_id",
    "component_id",
    "priority",
    "requested_date",
    "evidence_refs",
}


class WorkOrderError(ValueError):
    """Base class for work-order state errors."""


class WorkOrderNotFound(WorkOrderError):
    pass


class InvalidTransition(WorkOrderError):
    pass


def _new_id() -> str:
    return f"WO-{uuid.uuid4().hex[:10].upper()}"


def _append_history(
    db: Session, order: WorkOrder, action: str, comment: str = "", actor: str = "demo-user"
) -> None:
    db.add(
        WorkOrderHistory(
            id=f"WO-HIST-{uuid.uuid4().hex[:10].upper()}",
            work_order_id=order.id,
            action=action,
            comment=comment or "",
            actor=actor,
            timestamp=utcnow(),
        )
    )
    order.updated_at = utcnow()


def _validate_date(value: str | None) -> None:
    if value:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise WorkOrderError("requested_date must be an ISO date (YYYY-MM-DD)") from exc


def list_work_orders(db: Session) -> list[WorkOrder]:
    return list(db.scalars(select(WorkOrder).order_by(WorkOrder.created_at.desc())).all())


def get_work_order(db: Session, order_id: str) -> WorkOrder:
    order = db.get(WorkOrder, order_id)
    if order is None:
        raise WorkOrderNotFound(f"Work order {order_id} not found")
    return order


def create_work_order(db: Session, payload: WorkOrderCreate) -> WorkOrder:
    priority = payload.priority or "Medium"
    if priority not in ALLOWED_PRIORITIES:
        raise WorkOrderError(f"priority must be one of {sorted(ALLOWED_PRIORITIES)}")
    _validate_date(payload.requested_date)
    if not (payload.title or "").strip():
        raise WorkOrderError("title is required")

    order = WorkOrder(
        id=_new_id(),
        title=payload.title.strip(),
        description=payload.description or "",
        asset_id=payload.asset_id,
        component_id=payload.component_id,
        priority=priority,
        requested_date=payload.requested_date,
        status="draft",
        evidence_refs=list(payload.evidence_refs),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(order)
    db.flush()
    _append_history(db, order, "created", "Draft created from demo data")
    db.commit()
    db.refresh(order)
    return order


def update_work_order(db: Session, order_id: str, payload: WorkOrderUpdate) -> WorkOrder:
    order = get_work_order(db, order_id)
    if order.status != "draft":
        raise InvalidTransition("Only draft work orders can be edited")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS:
            continue
        if field == "priority" and value not in ALLOWED_PRIORITIES:
            raise WorkOrderError(f"priority must be one of {sorted(ALLOWED_PRIORITIES)}")
        if field == "requested_date":
            _validate_date(value)
        if field == "title" and not (value or "").strip():
            raise WorkOrderError("title cannot be empty")
        setattr(order, field, value)
    _append_history(db, order, "updated", "Draft fields updated")
    db.commit()
    db.refresh(order)
    return order


def submit_work_order(db: Session, order_id: str) -> WorkOrder:
    order = get_work_order(db, order_id)
    if order.status != "draft":
        raise InvalidTransition(f"Cannot submit a work order in status '{order.status}'")
    order.status = "pending_approval"
    _append_history(db, order, "submitted", "Submitted for approval")
    db.commit()
    db.refresh(order)
    return order


def approve_work_order(db: Session, order_id: str, comment: str = "") -> WorkOrder:
    order = get_work_order(db, order_id)
    if order.status != "pending_approval":
        raise InvalidTransition(f"Cannot approve a work order in status '{order.status}'")
    order.status = "approved"
    _append_history(db, order, "approved", comment)
    db.commit()
    db.refresh(order)
    return order


def reject_work_order(db: Session, order_id: str, comment: str = "") -> WorkOrder:
    order = get_work_order(db, order_id)
    if order.status != "pending_approval":
        raise InvalidTransition(f"Cannot reject a work order in status '{order.status}'")
    order.status = "rejected"
    _append_history(db, order, "rejected", comment)
    db.commit()
    db.refresh(order)
    return order
