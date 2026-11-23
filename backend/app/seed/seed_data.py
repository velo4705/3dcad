"""Idempotent seed of assets, pump components, manuals, integrations and demo activity.

All content is synthetic. Nothing here connects to real equipment, PLCs or cloud systems.
"""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.adapters.erp_bom_adapter import list_records
from app.models import (
    AgentRun,
    AgentStep,
    Asset,
    Component,
    IntegrationStatus,
    KnowledgeDocument,
    WorkOrder,
    WorkOrderHistory,
    utcnow,
)
from app.schemas import AgentStep as StepSchema
from app.services import knowledge_service, workflow_service

ASSETS: list[dict] = [
    {
        "id": "PUMP-DEMO-001",
        "name": "Centrifugal Pump P-101",
        "category": "Pump",
        "plant": "North Plant",
        "location": "Utilities / Pump Room A",
        "manufacturer": "Hydra Flow Systems",
        "model": "HFP-210",
        "serial_number": "SN-101-2024-0042",
        "criticality": "High",
        "status": "Needs attention",
        "description": (
            "Primary demo centrifugal pump. Elevated vibration at the drive-end bearing; "
            "under observation pending inspection. Demo data."
        ),
    },
    {
        "id": "PUMP-DEMO-002",
        "name": "Booster Pump P-102",
        "category": "Pump",
        "plant": "North Plant",
        "location": "Utilities / Pump Room A",
        "manufacturer": "Hydra Flow Systems",
        "model": "HFP-150",
        "serial_number": "SN-102-2024-0017",
        "criticality": "Medium",
        "status": "Running",
        "description": "Booster pump serving the process water header. Demo data.",
    },
    {
        "id": "PUMP-DEMO-003",
        "name": "Standby Pump P-103",
        "category": "Pump",
        "plant": "North Plant",
        "location": "Utilities / Pump Room B",
        "manufacturer": "Hydra Flow Systems",
        "model": "HFP-210",
        "serial_number": "SN-103-2023-0091",
        "criticality": "High",
        "status": "Standby",
        "description": "Duty/standby spare for P-101. Demo data.",
    },
    {
        "id": "MOTOR-DEMO-001",
        "name": "Pump Motor M-201",
        "category": "Motor",
        "plant": "North Plant",
        "location": "Utilities / Pump Room A",
        "manufacturer": "WEG Motors",
        "model": "IE3-7.5kW",
        "serial_number": "SN-M201-2024-1180",
        "criticality": "High",
        "status": "Running",
        "description": "7.5 kW IE3 induction motor driving P-101. Demo data.",
    },
    {
        "id": "MOTOR-DEMO-002",
        "name": "Agitator Motor M-202",
        "category": "Motor",
        "plant": "South Plant",
        "location": "Mixing / Line 4",
        "manufacturer": "WEG Motors",
        "model": "IE3-4kW",
        "serial_number": "SN-M202-2023-0444",
        "criticality": "Low",
        "status": "Running",
        "description": "Tank agitator drive motor. Demo data.",
    },
    {
        "id": "HX-DEMO-001",
        "name": "Plate Heat Exchanger E-301",
        "category": "Heat Exchanger",
        "plant": "North Plant",
        "location": "Process / Bay 2",
        "manufacturer": "Alfa Luma",
        "model": "PHE-64",
        "serial_number": "SN-E301-2022-0073",
        "criticality": "Medium",
        "status": "Running",
        "description": "Plate exchanger recovering waste heat. Demo data.",
    },
    {
        "id": "COMP-DEMO-001",
        "name": "Air Compressor C-401",
        "category": "Compressor",
        "plant": "North Plant",
        "location": "Utilities / Compressor House",
        "manufacturer": "Atlas North",
        "model": "GA-75",
        "serial_number": "SN-C401-2021-0399",
        "criticality": "High",
        "status": "Due for service",
        "description": "Plant instrument air compressor. Demo data.",
    },
    {
        "id": "CONV-DEMO-001",
        "name": "Conveyor Drive CV-501",
        "category": "Conveyor",
        "plant": "South Plant",
        "location": "Packaging / Line 1",
        "manufacturer": "Interroll Demo",
        "model": "CD-80",
        "serial_number": "SN-CV501-2024-0221",
        "criticality": "Medium",
        "status": "Running",
        "description": "Packaging line conveyor drive. Demo data.",
    },
    {
        "id": "TANK-DEMO-001",
        "name": "Buffer Tank T-601",
        "category": "Tank",
        "plant": "North Plant",
        "location": "Utilities / Tank Farm",
        "manufacturer": "SteelCraft",
        "model": "BT-5000",
        "serial_number": "SN-T601-2020-0112",
        "criticality": "Medium",
        "status": "Running",
        "description": "5,000 L buffer tank. Demo data.",
    },
    {
        "id": "VALVE-DEMO-001",
        "name": "Control Valve V-701",
        "category": "Valve",
        "plant": "North Plant",
        "location": "Process / Bay 2",
        "manufacturer": "FlowControl",
        "model": "CV-DN80",
        "serial_number": "SN-V701-2023-0877",
        "criticality": "Medium",
        "status": "Needs attention",
        "description": "Sticking actuator reported during rounds. Demo data.",
    },
    {
        "id": "FAN-DEMO-001",
        "name": "Cooling Fan F-801",
        "category": "Fan",
        "plant": "South Plant",
        "location": "HVAC / Roof",
        "manufacturer": "AeroVent",
        "model": "CF-900",
        "serial_number": "SN-F801-2022-0654",
        "criticality": "Low",
        "status": "Idle",
        "description": "Seasonal cooling fan currently idling. Demo data.",
    },
    {
        "id": "GEAR-DEMO-001",
        "name": "Gearbox G-901",
        "category": "Gearbox",
        "plant": "South Plant",
        "location": "Mixing / Line 4",
        "manufacturer": "David Brown Demo",
        "model": "GB-220",
        "serial_number": "SN-G901-2019-0301",
        "criticality": "High",
        "status": "Overdue",
        "description": "Gearbox with overdue oil change. Demo data.",
    },
]

COMPONENTS: list[dict] = [
    {
        "id": "CMP-CASING",
        "name": "Casing",
        "type": "housing",
        "description": "Cast-iron volute casing containing the impeller and wear ring.",
        "parent_id": None,
        "bom_part_number": "PMP-CAS-101",
        "supplier": "Northline Castings",
        "criticality": "High",
        "maintenance_notes": "Inspect for erosion and cracks during annual overhaul. Check mounting bolts.",
        "model_node_id": "casing",
    },
    {
        "id": "CMP-IMPELLER",
        "name": "Impeller",
        "type": "rotating part",
        "description": "Closed bronze impeller, 210 mm diameter.",
        "parent_id": "CMP-CASING",
        "bom_part_number": "PMP-IMP-204",
        "supplier": "Hydra Components",
        "criticality": "High",
        "maintenance_notes": "Check for imbalance and erosion; balance to ISO 1940 G6.3 after repair.",
        "model_node_id": "impeller",
    },
    {
        "id": "CMP-SHAFT",
        "name": "Shaft",
        "type": "rotating part",
        "description": "Hardened 40 mm drive shaft.",
        "parent_id": "CMP-CASING",
        "bom_part_number": "PMP-SFT-330",
        "supplier": "Hydra Components",
        "criticality": "High",
        "maintenance_notes": "Check runout at < 0.05 mm and inspect keyway for wear.",
        "model_node_id": "shaft",
    },
    {
        "id": "CMP-BEARINGS",
        "name": "Bearings",
        "type": "bearing",
        "description": "Deep-groove ball bearings, 6208-2RS, drive and non-drive end.",
        "parent_id": "CMP-SHAFT",
        "bom_part_number": "PMP-BRG-620",
        "supplier": "SKF Industrial Supply",
        "criticality": "High",
        "maintenance_notes": "Lubricate per SB-2025-014. Monitor vibration velocity and temperature.",
        "model_node_id": "bearings",
    },
    {
        "id": "CMP-COUPLING",
        "name": "Coupling",
        "type": "drive train",
        "description": "Flexible jaw coupling between motor and pump shaft.",
        "parent_id": "CMP-SHAFT",
        "bom_part_number": "PMP-CPL-115",
        "supplier": "Ruland Motion",
        "criticality": "Medium",
        "maintenance_notes": "Verify alignment at each PM; inspect elastomer spider for cracking.",
        "model_node_id": "coupling",
    },
    {
        "id": "CMP-MOTOR",
        "name": "Motor",
        "type": "motor",
        "description": "7.5 kW IE3 induction motor, 1480 rpm.",
        "parent_id": "CMP-CASING",
        "bom_part_number": "MTR-IE3-075",
        "supplier": "WEG Motors",
        "criticality": "High",
        "maintenance_notes": "Check cooling fan, terminal box seals and insulation resistance annually.",
        "model_node_id": "motor",
    },
    {
        "id": "CMP-SEAL",
        "name": "Mechanical Seal",
        "type": "seal",
        "description": "SiC/Viton mechanical face seal at the shaft penetration.",
        "parent_id": "CMP-SHAFT",
        "bom_part_number": "PMP-SEL-044",
        "supplier": "FlowSeal Ltd",
        "criticality": "High",
        "maintenance_notes": "Replace if leakage exceeds a few drops per minute; never run dry.",
        "model_node_id": "seal",
    },
]

DOCUMENTS: list[dict] = [
    {
        "id": "DOC-DEMO-001",
        "title": "DEMO — Pump P-101 Operations & Maintenance Manual",
        "doc_type": "manual",
        "applicability": ["PUMP-DEMO-001"],
        "source_name": "DEMO_P101_OM_Manual.pdf",
        "blocks": [
            (
                "Vibration inspection. Record vibration velocity at the drive-end and non-drive-end "
                "bearing housings with a handheld meter while the pump runs at normal speed. Place the "
                "probe on a clean, flat surface in horizontal, vertical and axial directions. Alert "
                "above 4.5 mm/s RMS and shut down for inspection above 7.1 mm/s RMS. If readings are "
                "asymmetric between ends, inspect the impeller for imbalance and check coupling "
                "alignment before the next start. Log every reading in the maintenance record. Demo data.",
                4,
                "Vibration inspection",
            ),
            (
                "Mechanical seal leak. Look for fluid at the seal faces and along the shaft. A few "
                "drops per minute is acceptable during run-in; a steady stream is not. Isolate and "
                "depressurise the pump before removing the seal. Replace the mechanical face seal, "
                "part number PMP-SEL-044, and inspect the shaft sleeve for scoring. Never run the pump "
                "dry after reassembly. Demo data.",
                5,
                "Mechanical seal leak",
            ),
            (
                "Impeller inspection. Isolate, lock out and drain the casing. Remove the casing cover "
                "and inspect the impeller for erosion, cracking and deposited solids. Check the wear "
                "ring clearance against the limit of 0.6 mm. Balance the impeller before reinstallation "
                "if material has been removed. Demo data.",
                7,
                "Impeller inspection",
            ),
        ],
    },
    {
        "id": "DOC-DEMO-002",
        "title": "DEMO — Preventive Maintenance SOP — Centrifugal Pumps",
        "doc_type": "procedure",
        "applicability": ["*"],
        "source_name": "DEMO_PM_SOP_Centrifugal_Pumps.md",
        "blocks": [
            (
                "Coupling alignment. At every six-month preventive maintenance visit, check coupling "
                "alignment using a dial indicator or laser tool with the pump isolated. Acceptable "
                "tolerance is 0.05 mm radial offset and 0.08 mm angular error. Re-shim the motor feet "
                "until readings are within tolerance, then recheck after tightening anchor bolts. "
                "Inspect the elastomer spider for cracking and replace the coupling if degraded. Demo data.",
                1,
                "Coupling alignment",
            ),
            (
                "Bearing lubrication. Lubricate the bearing housing with the approved grease at 2,000 "
                "operating hours or every six months, whichever comes first. Clean the grease fitting "
                "before applying the gun and allow old grease to purge. Record the date, grease batch "
                "and quantity in the CMMS. Do not overfill the housing. Demo data.",
                2,
                "Bearing lubrication",
            ),
            (
                "General inspection. Check that the baseplate is level, all guard covers are fitted "
                "and the suction strainer is clear. Compare current vibration readings with the "
                "commissioning baseline and escalate any sustained increase of more than 30 percent. "
                "Demo data.",
                3,
                "General inspection",
            ),
        ],
    },
    {
        "id": "DOC-DEMO-003",
        "title": "DEMO — Service Bulletin SB-2025-014 — Bearing Lubrication",
        "doc_type": "bulletin",
        "applicability": ["PUMP-DEMO-001"],
        "source_name": "DEMO_SB-2025-014_Bearing_Lubrication.pdf",
        "blocks": [
            (
                "Lubrication interval. Effective 1 March 2025, the bearing lubrication interval for "
                "P-101-class centrifugal pumps is reduced to 1,500 operating hours. Use NLGI 2 "
                "lithium-complex grease with extreme-pressure additives. The previous 2,000-hour "
                "interval in the preventive maintenance SOP is superseded for these pumps. Demo data.",
                1,
                "Lubrication interval",
            ),
            (
                "Grease specification. Do not mix grease types. Purge the old grease fully before "
                "regreasing with the approved NLGI 2 lithium-complex grease. Use approximately 25 g "
                "per bearing housing unless the housing data plate states otherwise. Dispose of used "
                "grease according to site procedure. Demo data.",
                1,
                "Grease specification",
            ),
            (
                "Follow-up inspection. After regreasing, run the pump for 15 minutes and record "
                "bearing temperature and vibration. Investigate any temperature rise above 10 degrees "
                "Celsius compared with the baseline. Demo data.",
                2,
                "Follow-up inspection",
            ),
        ],
    },
]

INTEGRATIONS: list[dict] = [
    {
        "key": "erp_bom",
        "name": "ERP / BOM",
        "status": "mock_connected",
        "kind": "mock",
        "description": "In-process mock bill of materials with realistic part records.",
        "details": {"mode": "in-process", "record_count": len(list_records())},
    },
    {
        "key": "cmms",
        "name": "CMMS",
        "status": "mock_connected",
        "kind": "mock",
        "description": "Mock maintenance notification adapter. No external system is contacted.",
        "details": {"system": "mock-cmms", "network_calls": 0},
    },
    {
        "key": "azure_openai",
        "name": "Azure OpenAI",
        "status": "not_configured",
        "kind": "optional",
        "description": "Optional answer synthesis. Local deterministic mode works without credentials.",
        "details": {},
    },
    {
        "key": "azure_search",
        "name": "Azure AI Search",
        "status": "not_configured",
        "kind": "optional",
        "description": "Optional adapter stub. Local retrieval uses SQLite FTS5.",
        "details": {},
    },
    {
        "key": "object_storage",
        "name": "Object Storage",
        "status": "local",
        "kind": "local",
        "description": "Uploads are stored as opaque blobs in the local data directory.",
        "details": {"provider": "local-filesystem"},
    },
]


def seed_assets(db: Session) -> None:
    for payload in ASSETS:
        if db.get(Asset, payload["id"]) is None:
            db.add(Asset(**payload, created_at=utcnow()))
    db.flush()
    for payload in COMPONENTS:
        if db.get(Component, payload["id"]) is None:
            db.add(Component(asset_id="PUMP-DEMO-001", **payload))
    db.commit()


def seed_documents(db: Session) -> None:
    for document in DOCUMENTS:
        if db.get(KnowledgeDocument, document["id"]) is not None:
            continue
        knowledge_service.create_document(
            db,
            document_id=document["id"],
            title=document["title"],
            doc_type=document["doc_type"],
            asset_applicability=document["applicability"],
            source_name=document["source_name"],
            storage_path=None,
            blocks=document["blocks"],
        )


def seed_integrations(db: Session) -> None:
    for payload in INTEGRATIONS:
        if db.get(IntegrationStatus, payload["key"]) is None:
            db.add(IntegrationStatus(**payload))
    db.commit()


def seed_work_orders(db: Session) -> None:
    specs = [
        {
            "id": "WO-DEMO-001",
            "title": "Investigate elevated vibration on P-101",
            "description": "Drive-end vibration trending above 4.5 mm/s RMS. Inspect bearings and coupling.",
            "asset_id": "PUMP-DEMO-001",
            "component_id": "CMP-BEARINGS",
            "priority": "High",
            "requested_date": "2026-12-02",
            "status": "pending_approval",
            "evidence_refs": [
                "DOC-DEMO-001-c001",
                "DOC-DEMO-002-c001",
            ],
        },
        {
            "id": "WO-DEMO-002",
            "title": "Replace mechanical seal on P-101",
            "description": "Steady seepage observed at the seal face during operator rounds.",
            "asset_id": "PUMP-DEMO-001",
            "component_id": "CMP-SEAL",
            "priority": "Medium",
            "requested_date": "2026-12-10",
            "status": "draft",
            "evidence_refs": ["DOC-DEMO-001-c002"],
        },
    ]
    for spec in specs:
        if db.get(WorkOrder, spec["id"]) is not None:
            continue
        order = WorkOrder(**spec, created_at=utcnow(), updated_at=utcnow())
        db.add(order)
        db.flush()
        actions = [("created", "Demo data: work order created")]
        if spec["status"] != "draft":
            actions.append(("submitted", "Demo data: submitted for approval"))
        for action, comment in actions:
            db.add(
                WorkOrderHistory(
                    id=f"WO-HIST-{uuid.uuid4().hex[:10].upper()}",
                    work_order_id=spec["id"],
                    action=action,
                    comment=comment,
                    actor="demo-user",
                    timestamp=utcnow(),
                )
            )
    db.commit()


def seed_agent_runs(db: Session) -> None:
    run_id = "RUN-DEMO-001"
    if db.get(AgentRun, run_id) is not None:
        return
    query = "What does the manual say about vibration inspection on P-101?"
    sources = knowledge_service.search(db, query, asset_id="PUMP-DEMO-001", top_k=3)
    run = AgentRun(
        id=run_id,
        query=query,
        asset_id="PUMP-DEMO-001",
        component_id="CMP-BEARINGS",
        status="completed",
        mode="local-demo",
        answer="Demo run: vibration limits and inspection sequence are documented in the P-101 manual.",
        citations=[],
        followups=["Show the coupling inspection procedure"],
        sources=[item.model_dump(mode="json") for item in sources],
        breakdown={},
        context_asset_id="PUMP-DEMO-001",
        context_component_id="CMP-BEARINGS",
        created_at=utcnow(),
    )
    db.add(run)
    db.flush()
    asset = db.get(Asset, "PUMP-DEMO-001")
    component = db.get(Component, "CMP-BEARINGS")
    steps: list[StepSchema] = workflow_service.build_steps(
        query, run_id, asset=asset, component=component, sources=sources
    )
    for order, step in enumerate(steps, start=1):
        db.add(
            AgentStep(
                id=f"STEP-DEMO-{order:02d}",
                run_id=run_id,
                step_order=order,
                agent_name=step.agent_name,
                status=step.status,
                input_summary=step.input_summary,
                output_summary=step.output_summary,
                sources=step.sources,
                duration_ms=step.duration_ms,
                duration_is_simulated=True,
            )
        )
    db.commit()


def seed_all(db: Session) -> None:
    """Seed everything; safe to call multiple times."""
    seed_assets(db)
    seed_documents(db)
    seed_integrations(db)
    seed_work_orders(db)
    seed_agent_runs(db)
