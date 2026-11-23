"""Mock ERP/BOM adapter with realistic bill-of-materials records."""

from __future__ import annotations

BOM_RECORDS: dict[str, dict] = {
    "PMP-CAS-101": {
        "part_number": "PMP-CAS-101",
        "description": "Volute casing, cast iron, DN100",
        "supplier": "Northline Castings",
        "lead_time_days": 21,
        "unit_cost_usd": 480.0,
    },
    "PMP-IMP-204": {
        "part_number": "PMP-IMP-204",
        "description": "Closed impeller, 210 mm, bronze",
        "supplier": "Hydra Components",
        "lead_time_days": 14,
        "unit_cost_usd": 615.0,
    },
    "PMP-SFT-330": {
        "part_number": "PMP-SFT-330",
        "description": "Hardened drive shaft, 40 mm",
        "supplier": "Hydra Components",
        "lead_time_days": 10,
        "unit_cost_usd": 295.0,
    },
    "PMP-BRG-620": {
        "part_number": "PMP-BRG-620",
        "description": "Deep-groove ball bearing, 6208-2RS",
        "supplier": "SKF Industrial Supply",
        "lead_time_days": 5,
        "unit_cost_usd": 78.0,
    },
    "PMP-CPL-115": {
        "part_number": "PMP-CPL-115",
        "description": "Flexible jaw coupling, 40 mm bore",
        "supplier": "Ruland Motion",
        "lead_time_days": 7,
        "unit_cost_usd": 165.0,
    },
    "MTR-IE3-075": {
        "part_number": "MTR-IE3-075",
        "description": "IE3 induction motor, 7.5 kW, 1480 rpm",
        "supplier": "WEG Motors",
        "lead_time_days": 18,
        "unit_cost_usd": 1240.0,
    },
    "PMP-SEL-044": {
        "part_number": "PMP-SEL-044",
        "description": "Mechanical face seal, SiC / Viton",
        "supplier": "FlowSeal Ltd",
        "lead_time_days": 9,
        "unit_cost_usd": 210.0,
    },
}


def lookup_component(part_number: str | None) -> dict | None:
    """Return a mock BOM record, or ``None`` for an unknown part number."""
    if not part_number:
        return None
    return BOM_RECORDS.get(part_number.strip().upper())


def list_records() -> list[dict]:
    """All mock BOM records (in-process only)."""
    return list(BOM_RECORDS.values())
