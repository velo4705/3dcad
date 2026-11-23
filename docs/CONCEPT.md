# MFG VisualIQ — Solution Concept & Relevance

> Manufacturing Visual Intelligence Accelerator
> *See the asset. Understand the asset. Act with context and control.*

This document captures the product concept from the companion slide deck
(`MFG_VisualIQ_Core_Concept_and_Relevance.pptx`). It is the "why" behind the
POC implemented in this repository.

---

## 1. The idea — from equipment records to visual intelligence

Manufacturing knowledge is often available, but disconnected from the physical
asset and the task at hand. A technician, engineer or supervisor is left to
bridge systems and people just to answer a simple question about a piece of
equipment.

MFG VisualIQ connects the dots around **an asset, a component, a question and a
next action** in one shared workspace. It is *one connected context — not
another isolated dashboard*.

The experience is built on three moves:

| Move | What the user does | What the system provides |
| --- | --- | --- |
| **SEE** | Explores an interactive 3D representation, selects a component, understands where it sits in the equipment | Navigation + context layer linked to enterprise component identifiers |
| **UNDERSTAND** | Brings manuals, SOPs, service history and BOM context into the same conversation | Approved evidence, retrieved and cited in asset context |
| **ACT** | Prepares evidence-backed diagnostic and maintenance workflows, with people approving consequential actions | Bounded, traceable specialist steps and a reviewable work-order draft |

## 2. Why it matters — the everyday problem

To answer one seemingly simple question ("Why is this pump vibrating?") a
technician may need to resolve:

- **Asset identity** — which machine, assembly or component are we discussing?
- **Technical knowledge** — which manual, revision, SOP or service bulletin applies?
- **Parts context** — what is the approved part number, revision or substitute?
- **Operational history** — has this happened before, and what was done?
- **Action pathway** — how do I turn the finding into a reviewed maintenance request?

The result today: time spent searching instead of solving, knowledge trapped in
documents and systems, inconsistent answers and handoffs, and work orders
missing useful context.

> The opportunity is not to replace every system — it is to make their
> information useful in the moment of work.

## 3. Relevance to modern manufacturing

VisualIQ addresses the gap between physical equipment, digital information and
operational execution. It is relevant because of:

- **Complex equipment** — assemblies have many parts, revisions and dependencies; visual context helps users orient themselves.
- **Distributed knowledge** — critical knowledge lives in manuals, SOPs, service bulletins, BOMs and expert experience.
- **Workforce enablement** — a contextual assistant helps users navigate approved knowledge and standard workflows.
- **Reliability pressure** — faster access to relevant evidence supports better troubleshooting and maintenance preparation.
- **Digital thread** — a reusable asset context connects engineering, service, maintenance and operations.

**Value hypothesis to validate:** reduce the time to identify components,
locate approved procedures and prepare complete work orders. No productivity or
cost-saving claim is made until measured against a customer baseline.

## 4. Who benefits

The same asset context serves different roles, each with a different decision:

- **Maintenance technician** — identify the component, find the right procedure, prepare a work request.
- **Reliability engineer** — investigate recurring failures, compare evidence, develop hypotheses.
- **Production supervisor** — understand asset context, outstanding work and approval status.
- **Service engineer** — map visible parts to approved identifiers and replacement information.
- **Manufacturing engineer** — curate technical content, review model mappings, publish trusted references.
- **IT/OT architect** — connect enterprise systems while respecting security boundaries and governance.

## 5. Experience concept — four connected views

A single asset workspace with four connected views, so the user never has to
rebuild context:

1. **Asset Explorer** — 3D model, component tree, metadata.
2. **Knowledge Hub** — manuals, SOPs, service records.
3. **Manufacturing Copilot** — question, evidence, citations.
4. **Maintenance Center** — draft, review, approval.

Shared context key: *asset · component · plant · user · evidence*.

## 6. Visual intelligence and asset onboarding

The 3D view is a **navigation and context layer**, linked to enterprise
component identifiers — not CAD truth or a dimensional inspection model.
Selecting a visible component highlights the 3D node, resolves its canonical
component ID, shows name/type/part number/parent asset, passes the selection
into the copilot and workflow context, and opens related documents and BOM
references.

Asset onboarding follows a guided intake (Asset Studio):

1. **Capture** — upload views, asset identity and known metadata.
2. **Prepare** — create a structured image-to-3D task with constraints and component hints.
3. **Generate** — run a generation workflow in an isolated job environment (simulated in this POC).
4. **Review** — inspect geometry, mapping confidence and missing/ambiguous regions.
5. **Publish** — link reviewed scene anchors to authoritative BOM/component IDs.

> Critical boundary: inferred geometry is a visual aid. CAD / PLM and approved
> engineering records remain authoritative.

## 7. Knowledge intelligence

The value is not "chatting with documents" — it is retrieving the right
*approved evidence* for this asset and component. The pipeline is:

**Sources** (manuals, SOPs, service bulletins, inspection reports) →
**Ingestion** (validate, extract, chunk, tag metadata) →
**Retrieval** (asset scope, document status, search/rank) →
**Evidence** (excerpts, source + revision, citations) →
**Answer** (grounded response, limitations, next steps).

Example question: *"What should I inspect if this pump is vibrating?"*
Expected behaviour: use selected asset/component context, cite retrieved source
passages, and say when evidence is insufficient.

## 8. Agentic intelligence

Specialist agents collaborate around one bounded task. A supervisor/orchestrator
coordinates focused capabilities; tools and permissions remain explicit:

- Asset Context Agent — resolve asset + component
- Knowledge Retrieval Agent — find relevant evidence
- Diagnostic Assistant — summarize hypotheses
- Parts Lookup Agent — find approved part context
- Maintenance Draft Agent — prepare a reviewable work order

Specialist steps are **traceable, bounded and evidence-aware** — not unrestricted
autonomous agents.

## 9. Example journey — a technician investigates pump vibration

1. Select asset — open `PUMP-DEMO-001`, pick the casing / bearing area.
2. Ask a question — "What should I inspect if this pump is vibrating?"
3. Retrieve evidence — search the relevant manual, SOP and service information.
4. Synthesize — present evidence-backed checks and clearly labelled hypotheses.
5. Prepare action — draft a maintenance request with asset, component and evidence context.
6. Human review — an approver reviews, edits and decides whether to submit downstream.

## 10. Architecture & enterprise fit

The POC runs locally; the same logical boundaries create a path toward Azure and
enterprise integration.

- **Experience** — React + TypeScript, Three.js asset explorer, Knowledge Hub, Copilot, Maintenance Center.
- **Application services** — FastAPI, asset/component API, knowledge service, workflow API, integration adapters.
- **AI & orchestration** — Azure OpenAI / local provider, retrieval, specialist agent steps, guardrails and approvals.
- **Data & connectivity** — SQLite / Azure SQL, local files / Blob, local search / Azure AI Search, ERP/BOM · PLM · CMMS · MES adapters.

VisualIQ **complements** the manufacturing landscape rather than replacing it:

| System of record | What it owns |
| --- | --- |
| PLM / CAD | Approved geometry, engineering structure |
| ERP / BOM | Part master, inventory / procurement |
| CMMS / EAM | Maintenance plans, work orders, history |
| MES / Historian | Operations context, alarms, telemetry |

Adapters preserve loose coupling and replaceability.

## 11. Trust & boundaries (non-negotiable)

- **Ground answers** — retrieve approved sources, cite document + revision, abstain when evidence is weak.
- **Respect engineering truth** — 3D geometry is illustrative unless sourced from approved CAD/PLM and reviewed.
- **Bound agent capabilities** — typed tools, least privilege, scoped context, read-only defaults.
- **Keep humans accountable** — review generated models, component mappings and consequential maintenance actions.
- **Protect plant operations** — no PLC or machine-control writes; respect IT/OT segmentation.

> Decision support and workflow preparation — not autonomous safety-critical control.

## 12. POC definition

**In scope (rich POC):** polished dashboard with seeded data; interactive pump
and component selection; image intake and simulated image-to-3D lifecycle;
PDF/TXT/Markdown ingestion and local retrieval; asset-aware copilot with
citations and local fallback; specialist workflow trace; work-order draft with
simulated human approval; mock ERP/BOM and CMMS views.

**Not claimed:** production identity/RBAC; live ERP/PLM/MES/CMMS integration;
production-grade vector RAG or model evaluation; engineering-accurate 3D
reconstruction; real-time OT/PLC connectivity; production HA/compliance;
autonomous maintenance execution.

> POC principle: demonstrate the connected experience honestly; make future
> productionization explicit.

## 13. Outcome

The POC makes the core concept tangible — **one asset, one shared context, and a
guided path from understanding to action**: See → Connect → Understand →
Coordinate → Prepare → Extend. A compelling demonstration of the product
hypothesis and a practical foundation for a measured Azure / enterprise pilot.

---

*Working concept / POC. Not an official Infosys product or endorsement.*
