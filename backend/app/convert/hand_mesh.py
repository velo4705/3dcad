"""Build a watertight hand mesh from MediaPipe's 21 3D landmarks.

This is a parametric anatomical prior, not photogrammetry: the landmarks define
the skeleton and the mesh wraps solid tissue around it.
"""

from __future__ import annotations

import numpy as np
import trimesh

# Each finger starts at its knuckle (MCP), not at the wrist. Only the thumb
# chain starts at the thumb base (1); the palm volume connects it to the wrist.
FINGER_CHAINS = (
    (1, 2, 3, 4),
    (5, 6, 7, 8),
    (9, 10, 11, 12),
    (13, 14, 15, 16),
    (17, 18, 19, 20),
)
PALM_POINTS = (0, 1, 5, 9, 13, 17)
FINGER_BASE_RADIUS = (9.5, 8.5, 8.5, 8.0, 7.5)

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

    # Palm: offset the wrist/knuckle polygon on both sides of its best-fit plane
    # and hull the result. A planar hull alone renders as a flat triangular fan.
    palm_points = points[list(PALM_POINTS)]
    centroid = palm_points.mean(axis=0)
    _, _, vh = np.linalg.svd(palm_points - centroid)
    normal = vh[-1]
    half_thickness = 14.0
    shell = np.vstack(
        (palm_points + normal * half_thickness, palm_points - normal * half_thickness)
    )
    parts.append(trimesh.Trimesh(vertices=shell).convex_hull)
    for index, point in zip(PALM_POINTS, palm_points, strict=True):
        sphere = trimesh.creation.icosphere(
            subdivisions=int(settings["subdivisions"]),
            radius=15.0 if index == 0 else 12.0,
        )
        sphere.apply_translation(point)
        parts.append(sphere)

    # Finger segments: spheres at joints and tapered cylinders between them.
    # Chains begin at the knuckles so fingers do not radiate from the wrist.
    for chain_index, chain in enumerate(FINGER_CHAINS):
        base_radius = FINGER_BASE_RADIUS[chain_index]
        for position, joint in enumerate(chain):
            radius = max(3.0, base_radius - position * 1.35)
            sphere = trimesh.creation.icosphere(
                subdivisions=int(settings["subdivisions"]), radius=radius
            )
            sphere.apply_translation(points[joint])
            parts.append(sphere)
        for position in range(len(chain) - 1):
            first, second = chain[position], chain[position + 1]
            radius = max(2.5, base_radius - position * 1.5 - 0.5)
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
        for fraction, radius in ((0.0, 26.0), (0.5, 24.0), (1.0, 22.0)):
            centre = wrist + direction * forearm_mm * fraction
            sphere = trimesh.creation.icosphere(
                subdivisions=int(settings["subdivisions"]), radius=radius
            )
            sphere.apply_translation(centre)
            parts.append(sphere)
        parts.append(
            trimesh.creation.cylinder(
                radius=24.0,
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
