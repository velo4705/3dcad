"""Grounded copilot: retrieve first, answer second, cite only real chunks."""

from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentRun
from app.models import AgentStep as StepRow
from app.providers.llm_provider import get_provider
from app.schemas import (
    AgentStep,
    AnswerTypeBreakdown,
    Asset,
    Citation,
    Component,
    CopilotContext,
    CopilotResponse,
    SearchResult,
)
from app.services import asset_service, knowledge_service, workflow_service

ABSTENTION = (
    "The local knowledge base has insufficient evidence to answer that. "
    "Try uploading the relevant manual or SOP."
)

ACTION_VERBS = re.compile(
    r"\b(inspect|check|lubricate|replace|torque|measure|verify|clean|align|"
    r"record|monitor|isolate|shut down)\b",
    re.I,
)


def _quote(text: str, limit: int = 220) -> str:
    """Return a short, exact substring of the chunk ending at a sentence boundary."""
    source = (text or "").strip()
    if len(source) <= limit:
        return source
    window = source[:limit]
    match = list(re.finditer(r"[.!?]\s", window))
    if match:
        return window[: match[-1].end() - 1].strip()
    return window.rsplit(" ", 1)[0].strip() + "…"


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def _hypotheses(query: str) -> list[str]:
    q = (query or "").lower()
    found: list[str] = []
    if any(word in q for word in ("vibration", "vibrate", "noise", "imbalance")):
        found.append(
            "Vibration may be linked to impeller imbalance, bearing wear, or coupling "
            "misalignment — confirm with the documented inspection sequence."
        )
    if any(word in q for word in ("leak", "leaking", "seal")):
        found.append(
            "Seal leakage may indicate worn seal faces, incorrect installation, or shaft "
            "scoring — inspect before concluding root cause."
        )
    if any(word in q for word in ("bearing", "grease", "lubric", "lubrication")):
        found.append(
            "Bearing noise or rising temperature may indicate lubrication breakdown; "
            "verify grease type and interval against the bulletin."
        )
    if "coupling" in q or "alignment" in q:
        found.append(
            "Coupling misalignment can cause vibration and premature bearing wear; "
            "check alignment during the next planned stop."
        )
    return found


def _suggested_actions(query: str, sources: list[SearchResult], hypotheses: list[str]) -> list[str]:
    actions: list[str] = []
    for source in sources:
        for sentence in _sentences(source.text):
            if ACTION_VERBS.search(sentence) and sentence not in actions:
                actions.append(_quote(sentence, 200))
            if len(actions) >= 4:
                break
        if len(actions) >= 4:
            break
    if workflow_service.wants_maintenance_draft(query):
        actions.append("Draft a maintenance work order from these findings and submit it for approval.")
    elif hypotheses and not actions:
        actions.append("Schedule an inspection during the next planned stop and record the findings.")
    return actions[:5]


def _followups(query: str, asset_id: str | None) -> list[str]:
    q = (query or "").lower()
    options: list[str] = []
    if "lubric" in q or "grease" in q or "bearing" in q:
        options = [
            "What grease type and interval are specified for the bearings?",
            "Show the coupling alignment procedure",
            "Draft a work order for the bearing inspection",
        ]
    elif "seal" in q or "leak" in q:
        options = [
            "Show the seal leak inspection steps",
            "Draft a maintenance work order for the seal leak",
            "Which parts are needed for the mechanical seal?",
        ]
    elif "coupling" in q or "alignment" in q:
        options = [
            "Show the coupling inspection procedure",
            "What vibration limits are documented?",
            "Draft a work order for coupling alignment",
        ]
    else:
        options = [
            "Show the vibration inspection procedure",
            "Show the coupling inspection procedure",
            "What does the bulletin say about bearing lubrication?",
        ]
    if asset_id and "asset" not in q:
        options.append(f"Summarise the maintenance history for {asset_id}")
    return options[:4]


def _citations(sources: list[SearchResult]) -> list[Citation]:
    return [
        Citation(
            chunk_id=result.chunk_id,
            document_title=result.document_title,
            page=result.page,
            section=result.section,
            quote=_quote(result.text),
        )
        for result in sources
    ]


def _persist_run(
    db: Session,
    *,
    run_id: str,
    query: str,
    asset_id: str | None,
    component_id: str | None,
    mode: str,
    answer: str,
    status: str,
    sources: list[SearchResult],
    citations: list[Citation],
    followups: list[str],
    breakdown: AnswerTypeBreakdown,
    steps: list[AgentStep],
) -> AgentRun:
    run = AgentRun(
        id=run_id,
        query=query,
        asset_id=asset_id,
        component_id=component_id,
        status=status,
        mode=mode,
        answer=answer,
        citations=[item.model_dump() for item in citations],
        followups=followups,
        sources=[item.model_dump(mode="json") for item in sources],
        breakdown=breakdown.model_dump(),
        context_asset_id=asset_id,
        context_component_id=component_id,
    )
    db.add(run)
    for order, step in enumerate(steps, start=1):
        db.add(
            StepRow(
                id=step.id,
                run_id=run_id,
                step_order=order,
                agent_name=step.agent_name,
                status=step.status,
                input_summary=step.input_summary,
                output_summary=step.output_summary,
                sources=step.sources,
                duration_ms=step.duration_ms,
                duration_is_simulated=bool(step.duration_is_simulated),
            )
        )
    db.commit()
    return run


def _to_response(db: Session, run: AgentRun) -> CopilotResponse:
    step_rows = db.scalars(
        select(StepRow).where(StepRow.run_id == run.id).order_by(StepRow.step_order)
    ).all()
    steps = [AgentStep.model_validate(step) for step in step_rows]
    asset = asset_service.get_asset(db, run.context_asset_id) if run.context_asset_id else None
    component = (
        asset_service.get_component(db, run.context_component_id) if run.context_component_id else None
    )
    return CopilotResponse(
        run_id=run.id,
        answer=run.answer,
        mode=run.mode,
        context=CopilotContext(
            asset=Asset.model_validate(asset) if asset else None,
            component=Component.model_validate(component) if component else None,
            sources=[SearchResult.model_validate(item) for item in run.sources],
        ),
        citations=[Citation.model_validate(item) for item in run.citations],
        suggested_followups=list(run.followups),
        steps=steps,
        answer_type_breakdown=AnswerTypeBreakdown.model_validate(run.breakdown),
    )


def chat(
    db: Session,
    message: str,
    asset_id: str | None = None,
    component_id: str | None = None,
    include_workflow: bool = False,
) -> CopilotResponse:
    """Answer a question strictly from retrieved local chunks and persist the run."""
    run_id = f"RUN-{uuid.uuid4().hex[:10].upper()}"
    query = (message or "").strip()
    provider = get_provider()

    # Retrieval ALWAYS happens first.
    sources = knowledge_service.search(db, query, asset_id=asset_id, top_k=5)
    asset = asset_service.get_asset(db, asset_id) if asset_id else None
    component = asset_service.get_component(db, component_id) if component_id else None

    steps = (
        workflow_service.build_steps(
            query, run_id, asset=asset, component=component, sources=sources
        )
        if include_workflow
        else []
    )

    if not sources:
        breakdown = AnswerTypeBreakdown(
            sourced_facts=[], diagnostic_hypotheses=[], suggested_actions=[]
        )
        answer = ABSTENTION
        citations: list[Citation] = []
        followups = [
            "Upload the relevant manual or SOP",
            "List the documents currently indexed",
        ]
        status = "abstained"
    else:
        citations = _citations(sources)
        facts = [
            f"{item.quote} — {item.document_title}, {item.section}, p.{item.page}"
            for item in citations[:4]
        ]
        hypotheses = _hypotheses(query)
        actions = _suggested_actions(query, sources, hypotheses)
        breakdown = AnswerTypeBreakdown(
            sourced_facts=facts,
            diagnostic_hypotheses=hypotheses,
            suggested_actions=actions,
        )
        answer = provider.synthesize(query, facts, hypotheses, actions)
        followups = _followups(query, asset_id)
        status = "completed"

    _persist_run(
        db,
        run_id=run_id,
        query=query,
        asset_id=asset_id,
        component_id=component_id,
        mode=provider.mode,
        answer=answer,
        status=status,
        sources=sources,
        citations=citations,
        followups=followups,
        breakdown=breakdown,
        steps=steps,
    )
    return _to_response(db, db.get(AgentRun, run_id))


def get_run(db: Session, run_id: str) -> CopilotResponse | None:
    run = db.get(AgentRun, run_id)
    return _to_response(db, run) if run else None
