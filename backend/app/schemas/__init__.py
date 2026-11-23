"""Pydantic v2 schemas mirroring the frontend API contract exactly."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Health(ORMModel):
    status: str
    app: str
    version: str
    mode: Literal["local-demo", "azure"]


class Asset(ORMModel):
    id: str
    name: str
    category: str
    plant: str
    location: str
    manufacturer: str
    model: str
    serial_number: str
    criticality: str
    status: str
    description: str
    created_at: datetime


class Component(ORMModel):
    id: str
    asset_id: str
    name: str
    type: str
    description: str
    parent_id: str | None
    bom_part_number: str
    supplier: str
    criticality: str
    maintenance_notes: str
    model_node_id: str


class KnowledgeDocument(ORMModel):
    id: str
    title: str
    doc_type: str
    asset_applicability: list[str]
    upload_date: datetime
    ingestion_status: str
    source_name: str
    chunk_count: int


class SearchResult(ORMModel):
    document_id: str
    document_title: str
    chunk_id: str
    text: str
    page: int
    section: str
    score: float
    source_ref: str


class AgentStep(ORMModel):
    id: str
    run_id: str
    agent_name: str
    status: str
    input_summary: str
    output_summary: str
    sources: list[str]
    duration_ms: int
    duration_is_simulated: bool


class Citation(ORMModel):
    chunk_id: str
    document_title: str
    page: int
    section: str
    quote: str


class CopilotContext(ORMModel):
    asset: Asset | None
    component: Component | None
    sources: list[SearchResult]


class AnswerTypeBreakdown(ORMModel):
    sourced_facts: list[str] = Field(default_factory=list)
    diagnostic_hypotheses: list[str] = Field(default_factory=list)
    suggested_actions: list[str] = Field(default_factory=list)


class CopilotResponse(ORMModel):
    run_id: str
    answer: str
    mode: Literal["local-demo", "azure"]
    context: CopilotContext
    citations: list[Citation]
    suggested_followups: list[str]
    steps: list[AgentStep]
    answer_type_breakdown: AnswerTypeBreakdown


class WorkOrderHistoryEntry(ORMModel):
    id: str
    action: str
    comment: str
    actor: str
    timestamp: datetime


class WorkOrder(ORMModel):
    id: str
    title: str
    description: str
    asset_id: str | None
    component_id: str | None
    priority: str
    requested_date: str | None
    status: str
    evidence_refs: list[str]
    created_at: datetime
    updated_at: datetime
    history: list[WorkOrderHistoryEntry]


class AssetJob(ORMModel):
    id: str
    asset_name: str
    asset_type: str
    plant: str
    description: str
    source_notes: str
    status: Literal["Submitted", "Preparing", "Awaiting Review", "Reviewed", "Failed"]
    created_at: datetime
    image_names: list[str]
    task_prompt: str


class Integration(ORMModel):
    key: str
    name: str
    status: Literal["mock_connected", "configured", "not_configured", "local"]
    kind: Literal["mock", "real", "optional", "local"]
    description: str
    details: dict[str, Any]


class ActivityItem(ORMModel):
    id: str
    type: str
    title: str
    timestamp: datetime


class StatusCount(ORMModel):
    status: str
    count: int


class RecentRun(ORMModel):
    id: str
    query: str
    asset_id: str | None
    created_at: datetime
    status: str


class Dashboard(ORMModel):
    total_assets: int
    assets_needing_attention: int
    open_work_orders: int
    indexed_documents: int
    recent_activity: list[ActivityItem]
    status_breakdown: list[StatusCount]
    recent_runs: list[RecentRun]


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------


class KnowledgeSearchRequest(BaseModel):
    query: str
    asset_id: str | None = None
    top_k: int = Field(default=5, ge=1, le=50)


class CopilotChatRequest(BaseModel):
    message: str
    asset_id: str | None = None
    component_id: str | None = None
    include_workflow: bool = False


class WorkOrderCreate(BaseModel):
    title: str
    description: str = ""
    asset_id: str | None = None
    component_id: str | None = None
    priority: str = "Medium"
    requested_date: str | None = None
    evidence_refs: list[str] = Field(default_factory=list)


class WorkOrderUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    asset_id: str | None = None
    component_id: str | None = None
    priority: str | None = None
    requested_date: str | None = None
    evidence_refs: list[str] | None = None


class ApprovalRequest(BaseModel):
    comment: str = ""
