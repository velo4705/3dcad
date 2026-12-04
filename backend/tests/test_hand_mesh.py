"""Parametric hand mesh from 21 landmarks."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.convert.hand_mesh import build_hand_mesh, prepare_landmarks


@dataclass
class Landmark:
    x: float
    y: float
    z: float


def sample_landmarks() -> list[Landmark]:
    points = np.zeros((21, 3), float)
    points[0] = (0, 0, 0)
    palms = {1: (-20, -30, 0), 5: (-18, -50, 0), 9: (-5, -55, 0), 13: (10, -50, 0), 17: (22, -40, 0)}
    for index, value in palms.items():
        points[index] = value
    for chain, base in (
        ((1, 2, 3, 4), np.array([-20.0, -30.0, 0.0])),
        ((5, 6, 7, 8), np.array([-18.0, -50.0, 0.0])),
        ((9, 10, 11, 12), np.array([-5.0, -55.0, 0.0])),
        ((13, 14, 15, 16), np.array([10.0, -50.0, 0.0])),
        ((17, 18, 19, 20), np.array([22.0, -40.0, 0.0])),
    ):
        for segment, index in enumerate(chain, start=1):
            direction = np.array([base[0] * 0.05, -35.0, -2.0 * segment])
            points[index] = base + direction * segment
    return [Landmark(float(x), float(y), float(z)) for x, y, z in points]


def test_prepare_landmarks_scales_to_wrist_middle_tip() -> None:
    prepared = prepare_landmarks(sample_landmarks(), target_length_mm=180)
    assert prepared.shape == (21, 3)
    assert np.isclose(np.linalg.norm(prepared[12] - prepared[0]), 180.0)


def test_build_hand_mesh_is_watertight() -> None:
    mesh, meta = build_hand_mesh(sample_landmarks(), detail="draft")
    assert meta["landmarks"] == 21
    assert meta["sub"] == 140
    assert mesh.is_watertight
    assert mesh.volume > 0
