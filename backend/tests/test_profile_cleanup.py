"""Holes that would make a non-manifold solid are dropped with a warning."""

from app.convert.profile_cleanup import clean_invalid_holes


def test_self_intersecting_outer_is_repaired() -> None:
    spec = {
        "units": "mm",
        "outer": {
            "shape": "polygon",
            "points": [[0, 0], [100, 0], [0, 60], [100, 60]],
        },
        "holes": [],
    }
    warnings = clean_invalid_holes(spec)
    assert any("Repaired" in warning for warning in warnings)
    assert len(spec["outer"]["points"]) >= 3


def test_spike_is_removed_from_outer_outline() -> None:
    spec = {
        "units": "mm",
        "outer": {
            "shape": "polygon",
            "points": [
                [0, 0], [100, 0], [100, 60], [60, 60],
                [70, 90], [55, 60], [0, 60],
            ],
        },
        "holes": [],
    }
    warnings = clean_invalid_holes(spec)
    assert any("spike" in warning for warning in warnings)
    assert [70, 90] not in spec["outer"]["points"]


def test_touching_hole_is_dropped() -> None:
    spec = {
        "units": "mm",
        "outer": {"shape": "rectangle", "width": 100, "height": 60},
        "holes": [
            {"shape": "polygon", "points": [[0, 0], [10, 0], [10, 10], [0, 10]]},
            {"shape": "polygon", "points": [[20, 20], [30, 20], [30, 30], [20, 30]]},
        ],
    }
    warnings = clean_invalid_holes(spec)
    assert len(spec["holes"]) == 1
    assert "touches the outer profile" in warnings[0]


def test_valid_hole_is_kept() -> None:
    spec = {
        "units": "mm",
        "outer": {"shape": "rectangle", "width": 100, "height": 60},
        "holes": [
            {"shape": "polygon", "points": [[20, 20], [30, 20], [30, 30], [20, 30]]},
        ],
    }
    assert clean_invalid_holes(spec) == []
    assert len(spec["holes"]) == 1
