"""Lund--Browder body-segment surface percentages for TBSA estimation.

Values are read from the Lund--Browder diagram (Lund & Browder 1944, as
reproduced in standard references): per-surface percentages with the
age-varying rows for half-head, thigh and lower leg. Adult values are the
15-year row carried forward (head half 4.5 at 15 yr in the diagram; adult
head total 7% per the classic chart, i.e. 3.5% per surface). Segment totals
sum to ~100% subject to the chart's own rounding.

Only surface segments are listed here (the photographed side). The hand
keeps its established project convention (2.5% total, 1.25% per surface)
via the legacy path, so hand surfaces are not listed.
"""

from __future__ import annotations

AGE_BANDS = ("adult", "15", "10", "5", "1", "0")

_HEAD_HALF = {"0": 9.5, "1": 8.5, "5": 6.5, "10": 5.5, "15": 4.5, "adult": 3.5}
_THIGH_SURFACE = {"0": 2.75, "1": 3.25, "5": 4.0, "10": 4.25, "15": 4.75, "adult": 4.75}
_LOWER_SURFACE = {"0": 2.5, "1": 2.5, "5": 2.5, "10": 3.0, "15": 3.75, "adult": 3.75}

# segment id -> (label, per-surface % by age band)
SURFACES: dict[str, tuple[str, dict[str, float]]] = {
    "head_anterior": ("Head (anterior)", _HEAD_HALF),
    "head_posterior": ("Head (posterior)", _HEAD_HALF),
    "neck_anterior": ("Neck (anterior)", {"adult": 1.0}),
    "neck_posterior": ("Neck (posterior)", {"adult": 1.0}),
    "trunk_anterior": ("Trunk (anterior)", {"adult": 13.0}),
    "trunk_posterior": ("Trunk (posterior)", {"adult": 13.0}),
    "buttock": ("Buttock (one side)", {"adult": 2.5}),
    "upper_arm_anterior": ("Upper arm (anterior)", {"adult": 2.0}),
    "upper_arm_posterior": ("Upper arm (posterior)", {"adult": 2.0}),
    "forearm_anterior": ("Forearm (anterior)", {"adult": 1.5}),
    "forearm_posterior": ("Forearm (posterior)", {"adult": 1.5}),
    "thigh_anterior": ("Thigh (anterior)", _THIGH_SURFACE),
    "thigh_posterior": ("Thigh (posterior)", _THIGH_SURFACE),
    "lower_leg_anterior": ("Lower leg (anterior)", _LOWER_SURFACE),
    "lower_leg_posterior": ("Lower leg (posterior)", _LOWER_SURFACE),
    "foot_dorsal": ("Foot (dorsal)", {"adult": 1.25}),
    "foot_plantar": ("Foot (plantar)", {"adult": 1.25}),
    "genitalia": ("Genitalia / perineum", {"adult": 1.0}),
}


def surface_percent(segment_id: str, age_band: str = "adult") -> float:
    """Lund--Browder %TBSA for one photographed surface of a segment."""
    if segment_id not in SURFACES:
        raise ValueError(f"unknown body segment: {segment_id}")
    if age_band not in AGE_BANDS:
        raise ValueError(f"unknown age band: {age_band}")
    _, by_age = SURFACES[segment_id]
    return float(by_age.get(age_band, by_age.get("adult", next(iter(by_age.values())))))


def list_segments() -> list[dict]:
    """Segment catalogue for the API/UI: id, label and adult surface %."""
    return [
        {
            "id": segment_id,
            "label": label,
            "surface_percent_adult": surface_percent(segment_id, "adult"),
            "age_varying": len(by_age) > 1,
        }
        for segment_id, (label, by_age) in SURFACES.items()
    ]
