"""Work-order CRUD and approval state transitions."""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import DbSession
from app.schemas import ApprovalRequest, WorkOrder, WorkOrderCreate, WorkOrderUpdate
from app.services import work_order_service

router = APIRouter(prefix="/work-orders", tags=["work-orders"])


def _handle_error(exc: work_order_service.WorkOrderError) -> HTTPException:
    code = 404 if isinstance(exc, work_order_service.WorkOrderNotFound) else 409
    return HTTPException(status_code=code, detail=str(exc))


@router.get("", response_model=list[WorkOrder])
def list_work_orders(db: DbSession) -> list[WorkOrder]:
    return [WorkOrder.model_validate(order) for order in work_order_service.list_work_orders(db)]


@router.post("", response_model=WorkOrder, status_code=status.HTTP_201_CREATED)
def create_work_order(payload: WorkOrderCreate, db: DbSession) -> WorkOrder:
    try:
        order = work_order_service.create_work_order(db, payload)
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc
    return WorkOrder.model_validate(order)


@router.get("/{order_id}", response_model=WorkOrder)
def get_work_order(order_id: str, db: DbSession) -> WorkOrder:
    try:
        return WorkOrder.model_validate(work_order_service.get_work_order(db, order_id))
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc


@router.patch("/{order_id}", response_model=WorkOrder)
def update_work_order(order_id: str, payload: WorkOrderUpdate, db: DbSession) -> WorkOrder:
    try:
        order = work_order_service.update_work_order(db, order_id, payload)
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc
    return WorkOrder.model_validate(order)


@router.post("/{order_id}/submit", response_model=WorkOrder)
def submit_work_order(order_id: str, db: DbSession) -> WorkOrder:
    try:
        order = work_order_service.submit_work_order(db, order_id)
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc
    return WorkOrder.model_validate(order)


@router.post("/{order_id}/approve", response_model=WorkOrder)
def approve_work_order(order_id: str, payload: ApprovalRequest, db: DbSession) -> WorkOrder:
    try:
        order = work_order_service.approve_work_order(db, order_id, payload.comment)
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc
    return WorkOrder.model_validate(order)


@router.post("/{order_id}/reject", response_model=WorkOrder)
def reject_work_order(order_id: str, payload: ApprovalRequest, db: DbSession) -> WorkOrder:
    try:
        order = work_order_service.reject_work_order(db, order_id, payload.comment)
    except work_order_service.WorkOrderError as exc:
        raise _handle_error(exc) from exc
    return WorkOrder.model_validate(order)
