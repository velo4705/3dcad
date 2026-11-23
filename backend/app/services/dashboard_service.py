"""Dashboard aggregates computed from local demo data."""

from __future__ import annotations

from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentRun, Asset, AssetGenerationJob, KnowledgeDocument, WorkOrder
from app.schemas import ActivityItem, Dashboard, RecentRun, StatusCount

ATTENTION_STATUSES = {"needs attention", "overdue", "down", "fault"}
CLOSED_ORDER_STATUSES = {"approved", "rejected", "completed", "closed"}


def get_dashboard(db: Session) -> Dashboard:
    assets = list(db.scalars(select(Asset)).all())
    status_counts = Counter(asset.status for asset in assets)
    orders = list(db.scalars(select(WorkOrder)).all())
    documents = list(db.scalars(select(KnowledgeDocument)).all())
    jobs = list(db.scalars(select(AssetGenerationJob)).all())
    runs = list(
        db.scalars(select(AgentRun).order_by(AgentRun.created_at.desc()).limit(6)).all()
    )

    activity: list[ActivityItem] = []
    for order in orders:
        activity.append(
            ActivityItem(
                id=order.id,
                type="work_order",
                title=f"{order.title} ({order.status})",
                timestamp=order.updated_at,
            )
        )
    for run in runs:
        activity.append(
            ActivityItem(
                id=run.id,
                type="agent_run",
                title=f"Copilot run: {run.query[:70]}",
                timestamp=run.created_at,
            )
        )
    for document in documents:
        activity.append(
            ActivityItem(
                id=document.id,
                type="document",
                title=f"Indexed: {document.title}",
                timestamp=document.upload_date,
            )
        )
    for job in jobs:
        activity.append(
            ActivityItem(
                id=job.id,
                type="asset_job",
                title=f"Image-to-3D intake: {job.asset_name}",
                timestamp=job.created_at,
            )
        )
    activity.sort(key=lambda item: item.timestamp, reverse=True)

    return Dashboard(
        total_assets=len(assets),
        assets_needing_attention=sum(
            count for status, count in status_counts.items() if status.lower() in ATTENTION_STATUSES
        ),
        open_work_orders=sum(
            1 for order in orders if order.status.lower() not in CLOSED_ORDER_STATUSES
        ),
        indexed_documents=sum(1 for doc in documents if doc.ingestion_status == "indexed"),
        recent_activity=activity[:8],
        status_breakdown=[
            StatusCount(status=status, count=count)
            for status, count in sorted(status_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        recent_runs=[
            RecentRun(
                id=run.id,
                query=run.query,
                asset_id=run.asset_id,
                created_at=run.created_at,
                status=run.status,
            )
            for run in runs[:5]
        ],
    )


def document_count(db: Session) -> int:
    """Indexed document count (used by other services)."""
    return int(
        db.scalar(
            select(func.count())
            .select_from(KnowledgeDocument)
            .where(KnowledgeDocument.ingestion_status == "indexed")
        )
        or 0
    )
