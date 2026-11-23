"""Bounded orchestrator that turns specialist plans into persisted step records."""

from __future__ import annotations

import uuid

from app.agents.specialist_steps import SpecialistContext, build_specialist_plan, wants_maintenance_draft
from app.models import Asset, Component
from app.schemas import AgentStep, SearchResult

__all__ = ["build_steps", "wants_maintenance_draft"]


def build_steps(
    query: str,
    run_id: str,
    *,
    asset: Asset | None = None,
    component: Component | None = None,
    sources: list[SearchResult] | None = None,
) -> list[AgentStep]:
    """Build the ordered specialist steps for a single copilot run.

    Diagnostic requests always produce AssetContext → KnowledgeRetrieval → Diagnostic
    → PartsLookup. A fifth step, MaintenanceDraft, is appended only when the request
    mentions maintenance / work order / draft.
    """
    context = SpecialistContext(
        query=query,
        asset=asset,
        component=component,
        sources=tuple(sources or []),
    )
    return [
        AgentStep(
            id=f"STEP-{uuid.uuid4().hex[:10].upper()}",
            run_id=run_id,
            agent_name=spec.agent_name,
            status="completed",
            input_summary=spec.input_summary,
            output_summary=spec.output_summary,
            sources=list(spec.sources),
            duration_ms=spec.duration_ms,
            duration_is_simulated=True,
        )
        for spec in build_specialist_plan(context)
    ]
