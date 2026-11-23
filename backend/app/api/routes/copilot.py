"""Grounded copilot chat and persisted run retrieval."""

from fastapi import APIRouter, HTTPException

from app.api.deps import DbSession
from app.schemas import CopilotChatRequest, CopilotResponse
from app.services import copilot_service

router = APIRouter(prefix="/copilot", tags=["copilot"])


@router.post("/chat", response_model=CopilotResponse)
def chat(payload: CopilotChatRequest, db: DbSession) -> CopilotResponse:
    if not (payload.message or "").strip():
        raise HTTPException(status_code=400, detail="message must not be empty")
    return copilot_service.chat(
        db,
        payload.message,
        asset_id=payload.asset_id,
        component_id=payload.component_id,
        include_workflow=payload.include_workflow,
    )


@router.get("/runs/{run_id}", response_model=CopilotResponse)
def get_run(run_id: str, db: DbSession) -> CopilotResponse:
    response = copilot_service.get_run(db, run_id)
    if response is None:
        raise HTTPException(status_code=404, detail="Copilot run not found")
    return response
