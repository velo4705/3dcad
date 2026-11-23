"""Typed, bounded, evidence-aware specialist step definitions.

These are pure functions over demo context: no tool calls, no network, no side effects.
The workflow service turns the resulting specs into persisted ``AgentStep`` records.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.adapters.erp_bom_adapter import lookup_component
from app.models import Asset, Component
from app.schemas import SearchResult

MAINTENANCE_INTENT = re.compile(
    r"\b(maintenance|work\s*-?\s*order|draft|request|repair|service|approve)\b", re.I
)


@dataclass(frozen=True)
class SpecialistContext:
    """Everything a specialist is allowed to see for one run."""

    query: str
    asset: Asset | None = None
    component: Component | None = None
    sources: tuple[SearchResult, ...] = ()


@dataclass(frozen=True)
class StepSpec:
    """A single bounded specialist step before persistence."""

    agent_name: str
    input_summary: str
    output_summary: str
    sources: tuple[str, ...]
    duration_ms: int


def wants_maintenance_draft(query: str) -> bool:
    return bool(MAINTENANCE_INTENT.search(query or ""))


def _short(text: str, limit: int = 150) -> str:
    clean = " ".join((text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def _parts_summary(component: Component | None) -> str:
    if component is None:
        return "No component selected; no BOM lookup performed."
    record = lookup_component(component.bom_part_number)
    if record is None:
        return f"BOM {component.bom_part_number or 'unspecified'}: no mock record found."
    return (
        f"BOM {record['part_number']} ({record['description']}): supplier {record['supplier']}, "
        f"lead time {record['lead_time_days']} days (mock data)."
    )


def build_specialist_plan(context: SpecialistContext) -> list[StepSpec]:
    """Return the ordered specialist plan.

    Four steps are always produced for a diagnostic request. The fifth step,
    ``MaintenanceDraft``, is appended only when the request explicitly asks for
    maintenance / a work order / a draft.
    """
    sources = context.sources
    source_refs = tuple(result.source_ref for result in sources)
    jitter = len(context.query or "") % 7
    asset_label = context.asset.name if context.asset else "no asset selected"
    component_label = context.component.name if context.component else "no component selected"
    evidence_summary = _short("; ".join(source_refs[:3])) if source_refs else "no retrieved evidence"
    top_fact = _short(sources[0].text) if sources else "no retrieved evidence"

    plan = [
        StepSpec(
            agent_name="AssetContext",
            input_summary=f"Resolve asset/component context for: {_short(context.query, 90)}",
            output_summary=f"Context: {asset_label} / {component_label}. Demo plant data only.",
            sources=(f"asset:{context.asset.id}",) if context.asset else (),
            duration_ms=28 + jitter,
        ),
        StepSpec(
            agent_name="KnowledgeRetrieval",
            input_summary="Retrieve grounded chunks from the local document index",
            output_summary=f"Retrieved {len(sources)} chunk(s). Sources: {evidence_summary}.",
            sources=source_refs,
            duration_ms=96 + jitter,
        ),
        StepSpec(
            agent_name="Diagnostic",
            input_summary="Form bounded hypotheses using retrieved evidence only",
            output_summary=f"Evidence-backed observation: {top_fact}.",
            sources=source_refs,
            duration_ms=74 + jitter,
        ),
        StepSpec(
            agent_name="PartsLookup",
            input_summary="Cross-reference BOM identifiers from the mock ERP adapter",
            output_summary=_parts_summary(context.component),
            sources=(
                (context.component.bom_part_number,)
                if context.component and context.component.bom_part_number
                else ()
            ),
            duration_ms=43 + jitter,
        ),
    ]

    if wants_maintenance_draft(context.query):
        plan.append(
            StepSpec(
                agent_name="MaintenanceDraft",
                input_summary="Assemble a reviewable maintenance work-order draft",
                output_summary=(
                    "Draft prepared with evidence references; human approval required before execution."
                ),
                sources=source_refs,
                duration_ms=61 + jitter,
            )
        )
    return plan
