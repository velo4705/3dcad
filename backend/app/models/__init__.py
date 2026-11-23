"""SQLAlchemy ORM models for the MFG VisualIQ demo datastore.

All identifiers are strings with human-readable prefixes. JSON columns hold small,
self-contained demo structures (applicability lists, citations, history entries).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def utcnow() -> datetime:
    """Timezone-naive UTC timestamp (SQLite friendly)."""
    return datetime.now(UTC).replace(tzinfo=None)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80))
    plant: Mapped[str] = mapped_column(String(120))
    location: Mapped[str] = mapped_column(String(160))
    manufacturer: Mapped[str] = mapped_column(String(120))
    model: Mapped[str] = mapped_column(String(120))
    serial_number: Mapped[str] = mapped_column(String(120))
    criticality: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(60), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    components: Mapped[list[Component]] = relationship(
        back_populates="asset", cascade="all, delete-orphan", order_by="Component.id"
    )


class Component(Base):
    __tablename__ = "components"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(160))
    type: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    parent_id: Mapped[str | None] = mapped_column(
        String(80), ForeignKey("components.id", ondelete="SET NULL"), nullable=True
    )
    bom_part_number: Mapped[str] = mapped_column(String(80), default="")
    supplier: Mapped[str] = mapped_column(String(120), default="")
    criticality: Mapped[str] = mapped_column(String(40), default="Medium")
    maintenance_notes: Mapped[str] = mapped_column(Text, default="")
    model_node_id: Mapped[str] = mapped_column(String(80), index=True)

    asset: Mapped[Asset] = relationship(back_populates="components")
    parent: Mapped[Component | None] = relationship(
        back_populates="children", remote_side=[id], uselist=False
    )
    children: Mapped[list[Component]] = relationship(back_populates="parent")


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    title: Mapped[str] = mapped_column(String(240))
    doc_type: Mapped[str] = mapped_column(String(80), default="manual")
    asset_applicability: Mapped[list[str]] = mapped_column(JSON, default=list)
    upload_date: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ingestion_status: Mapped[str] = mapped_column(String(40), default="indexed")
    source_name: Mapped[str] = mapped_column(String(240), default="")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    # Internal filesystem location (never exposed in API schemas).
    storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="KnowledgeChunk.chunk_index"
    )


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    page: Mapped[int] = mapped_column(Integer, default=1)
    section: Mapped[str] = mapped_column(String(200), default="Document")
    source_ref: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class AssetGenerationJob(Base):
    __tablename__ = "asset_generation_jobs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    asset_name: Mapped[str] = mapped_column(String(200))
    asset_type: Mapped[str] = mapped_column(String(80), default="pump")
    plant: Mapped[str] = mapped_column(String(120), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    source_notes: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="Submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    image_names: Mapped[list[str]] = mapped_column(JSON, default=list)
    task_prompt: Mapped[str] = mapped_column(Text, default="")


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    query: Mapped[str] = mapped_column(Text, default="")
    asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    component_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="completed")
    mode: Mapped[str] = mapped_column(String(40), default="local-demo")
    answer: Mapped[str] = mapped_column(Text, default="")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    followups: Mapped[list[str]] = mapped_column(JSON, default=list)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    breakdown: Mapped[dict[str, list[str]]] = mapped_column(JSON, default=dict)
    context_asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    context_component_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    steps: Mapped[list[AgentStep]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="AgentStep.step_order"
    )


class AgentStep(Base):
    __tablename__ = "agent_steps"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("agent_runs.id", ondelete="CASCADE"), index=True
    )
    step_order: Mapped[int] = mapped_column(Integer, default=0)
    agent_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(40), default="completed")
    input_summary: Mapped[str] = mapped_column(Text, default="")
    output_summary: Mapped[str] = mapped_column(Text, default="")
    sources: Mapped[list[str]] = mapped_column(JSON, default=list)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    duration_is_simulated: Mapped[bool] = mapped_column(Integer, default=1)

    run: Mapped[AgentRun] = relationship(back_populates="steps")


class WorkOrder(Base):
    __tablename__ = "work_orders"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    component_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    priority: Mapped[str] = mapped_column(String(40), default="Medium")
    requested_date: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="draft", index=True)
    evidence_refs: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    history: Mapped[list[WorkOrderHistory]] = relationship(
        back_populates="work_order",
        cascade="all, delete-orphan",
        order_by="WorkOrderHistory.timestamp",
    )


class WorkOrderHistory(Base):
    __tablename__ = "work_order_history"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    work_order_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("work_orders.id", ondelete="CASCADE"), index=True
    )
    action: Mapped[str] = mapped_column(String(60))
    comment: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(120), default="demo-user")
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    work_order: Mapped[WorkOrder] = relationship(back_populates="history")


class IntegrationStatus(Base):
    __tablename__ = "integration_status"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
