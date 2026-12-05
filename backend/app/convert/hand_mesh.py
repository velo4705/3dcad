"""Build a watertight hand mesh from MediaPipe's 21 3D landmarks.

This is a parametric anatomical prior, not photogrammetry: the landmarks define
the skeleton and the mesh wraps solid tissue around it.
"""

from __future__ import annotations

import numpy as np
import trimesh

FINGER_CHAINS = (
    (0, 1, 2, 3, 4),
    (0, 5, 6, 7, 8),
    (0, 9, 10, 11, 12),
    (0, 13, 14, 15, 16),
    (0, 17, 18, 19, 20),
)
PALM_POINTS = (0, 1, 5, 9, 13, 17)

DETAIL_LEVELS = {
    "draft": {"subdivisions": 1, "sections": 8, "sub": 140},
    "balanced": {"subdivisions": 2, "sections": 16, "sub": 200},
    "ultra": {"subdivisions": 3, "sections": 32, "sub": 250},
}


def prepare_landmarks(world_landmarks: list[object], target_length_mm: float = 180.0) -> np.ndarray:
    """Convert world landmarks (metres) to a centred millimetre-scale skeleton."""
    points = np.array(
        [[float(point.x), float(point.y), float(point.z)] for point in world_landmarks],
        dtype=float,
    )
    if points.shape != (21, 3):
        raise ValueError("a hand needs exactly 21 world landmarks")
    length = float(np.linalg.norm(points[12] - points[0]))
    if length <= 1e-6:
        raise ValueError("degenerate hand landmarks")
    points = (points - points[0]) * (target_length_mm / length)
    return points


def build_hand_mesh(
    world_landmarks: list[object],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
) -> tuple[trimesh.Trimesh, dict]:
    settings = DETAIL_LEVELS.get(detail, DETAIL_LEVELS["balanced"])
    points = prepare_landmarks(world_landmarks, target_length_mm)
    parts: list[trimesh.Trimesh] = []

    # Palm: a convex tissue volume around wrist and knuckles.
    palm_points = points[list(PALM_POINTS)]
    palm = trimesh.Trimesh(vertices=palm_points).convex_hull
    for point in palm_points:
        sphere = trimesh.creation.icosphere(
            subdivisions=int(settings["subdivisions"]), radius=9.0
        )
        sphere.apply_translation(point)
        parts.append(sphere)
    parts.append(palm)

    # Finger segments: spheres at joints and tapered cylinders between them.
    for chain_index, chain in enumerate(FINGER_CHAINS):
        for position, joint in enumerate(chain):
            radius = max(2.5, 9.0 - position * 1.25 - chain_index * 0.35)
            sphere = trimesh.creation.icosphere(
                subdivisions=int(settings["subdivisions"]), radius=radius
            )
            sphere.apply_translation(points[joint])
            parts.append(sphere)
        for position in range(len(chain) - 1):
            first, second = chain[position], chain[position + 1]
            radius = max(2.0, 7.5 - position * 1.1 - chain_index * 0.3)
            segment = trimesh.creation.cylinder(
                radius=radius,
                sections=int(settings["sections"]),
                segment=np.vstack((points[first], points[second])),
            )
            parts.append(segment)

    if forearm_mm > 0:
        # Extend from the wrist opposite the palm direction. A tapered capsule
        # keeps the forearm visually plausible without claiming anatomical truth.
        palm_direction = points[[5, 9, 13, 17]].mean(axis=0)
        norm = np.linalg.norm(palm_direction)
        direction = -palm_direction / norm if norm > 1e-6 else np.array([0.0, 1.0, 0.0])
        wrist = points[0]
        end = wrist + direction * forearm_mm
        for fraction in (0.0, 0.5, 1.0):
            centre = wrist + direction * forearm_mm * fraction
            radius = 34.0 - 8.0 * fraction
            sphere = trimesh.creation.icosphere(
                subdivisions=int(settings["subdivisions"]), radius=radius
            )
            sphere.apply_translation(centre)
            parts.append(sphere)
        parts.append(
            trimesh.creation.cylinder(
                radius=30.0,
                sections=int(settings["sections"]),
                segment=np.vstack((wrist, end)),
            )
        )

    mesh = trimesh.boolean.union(parts, engine="manifold")
    mesh.fix_normals()
    meta = {
        "engine": "landmark-parametric",
        "detail": detail if detail in DETAIL_LEVELS else "balanced",
        "sub": settings["sub"],
        "landmarks": len(points),
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "target_length_mm": target_length_mm,
        "forearm_mm": forearm_mm,
    }
    return mesh, meta
