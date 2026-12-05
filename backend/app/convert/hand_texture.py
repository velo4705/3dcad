"""Project photo colour onto a landmark-fitted hand mesh.

No learned view synthesis: a least-squares affine camera maps MediaPipe world
landmarks to image pixels, then each mesh vertex samples the source photo.
Red/dark pixels are flagged as possible injuries for visual triage only.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh

FALLBACK_SKIN = np.array([205, 168, 145], dtype=np.uint8)
INJURY_COLOUR = np.array([220, 40, 30], dtype=np.uint8)


def fit_image_projection(
    world_landmarks: list[object],
    screen_landmarks: list[object],
    image_width: int,
    image_height: int,
) -> np.ndarray:
    """Fit world-3D -> pixel-2D affine coefficients from the 21 landmarks."""
    world = np.array(
        [[point.x, point.y, point.z] for point in world_landmarks], dtype=np.float64
    )
    screen = np.array(
        [[point.x * image_width, point.y * image_height] for point in screen_landmarks],
        dtype=np.float64,
    )
    if world.shape != (21, 3) or screen.shape != (21, 2):
        raise ValueError("need 21 paired world and screen landmarks")
    design = np.column_stack((world, np.ones(len(world))))
    coefficients, *_ = np.linalg.lstsq(design, screen, rcond=None)
    return coefficients


def project_points(
    points_mm: np.ndarray,
    *,
    world_origin: np.ndarray,
    mm_per_world_unit: float,
    coefficients: np.ndarray,
) -> np.ndarray:
    """Convert fitted mesh vertices back to world space and project to pixels."""
    world_points = points_mm / mm_per_world_unit + world_origin
    design = np.column_stack((world_points, np.ones(len(world_points))))
    return design @ coefficients


def injury_mask(image_rgb: np.ndarray, roi: np.ndarray | None = None) -> np.ndarray:
    """Flag redder-than-local-skin regions inside the hand ROI.

    Uses the detected hand itself as the colour baseline so dark skin tones,
    creases and ordinary shadows are not mislabelled as injuries. Do not use
    absolute darkness as evidence — it unfairly flags darker skin and is not a
    reliable visual sign of injury. This remains a colour heuristic only.
    """
    hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV)
    hue = hsv[:, :, 0].astype(float)
    saturation = hsv[:, :, 1].astype(float)
    value = hsv[:, :, 2].astype(float)
    redness = image_rgb[:, :, 0].astype(float) - (
        image_rgb[:, :, 1].astype(float) + image_rgb[:, :, 2].astype(float)
    ) / 2

    region = roi if roi is not None else np.ones(image_rgb.shape[:2], dtype=bool)
    valid = region & (value > 30) & (saturation > 15)
    if not valid.any():
        return np.zeros(image_rgb.shape[:2], dtype=bool)

    baseline_hue = float(np.median(hue[valid]))
    baseline_redness = float(np.median(redness[valid]))
    baseline_value = float(np.median(value[valid]))
    hue_drop = (baseline_hue - hue + 180) % 180
    result = (
        (hue_drop >= 8)
        & (redness >= baseline_redness + 12)
        & (value >= baseline_value * 0.7)
        & (saturation >= 40)
        & region
    )
    return result


def landmark_roi(screen_landmarks: list[object], width: int, height: int) -> np.ndarray:
    """Convex hull of the detected hand, expanded slightly for tissue edges."""
    points = np.array(
        [[point.x * width, point.y * height] for point in screen_landmarks],
        dtype=np.float32,
    )
    hull = cv2.convexHull(points.reshape(-1, 1, 2))
    roi = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(roi, hull.astype(np.int32), 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    return cv2.dilate(roi, kernel, iterations=1).astype(bool)


def colourise_hand(
    mesh: trimesh.Trimesh,
    *,
    image_rgb: np.ndarray,
    world_landmarks: list[object],
    screen_landmarks: list[object],
    target_length_mm: float,
) -> tuple[trimesh.Trimesh, dict]:
    """Assign sampled photo colours to mesh vertices."""
    height, width = image_rgb.shape[:2]
    world = np.array(
        [[point.x, point.y, point.z] for point in world_landmarks], dtype=np.float64
    )
    origin = world[0].copy()
    length = float(np.linalg.norm(world[12] - world[0]))
    if length <= 1e-6:
        raise ValueError("degenerate hand landmarks")
    mm_per_world_unit = target_length_mm / length

    coefficients = fit_image_projection(
        world_landmarks, screen_landmarks, width, height
    )
    projected = project_points(
        mesh.vertices,
        world_origin=origin,
        mm_per_world_unit=mm_per_world_unit,
        coefficients=coefficients,
    )
    map_x = projected[:, 0].astype(np.float32).reshape(-1, 1)
    map_y = projected[:, 1].astype(np.float32).reshape(-1, 1)
    sampled = cv2.remap(
        image_rgb,
        map_x,
        map_y,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=tuple(int(value) for value in FALLBACK_SKIN),
    ).reshape(-1, 3)

    inside = (
        (projected[:, 0] >= 0) & (projected[:, 0] < width)
        & (projected[:, 1] >= 0) & (projected[:, 1] < height)
    )
    roi = landmark_roi(screen_landmarks, width, height)
    image_injury = injury_mask(image_rgb, roi)
    sampled_injury = cv2.remap(
        image_injury.astype(np.uint8),
        map_x,
        map_y,
        cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    ).reshape(-1) > 0

    colours = np.full((len(mesh.vertices), 4), 255, dtype=np.uint8)
    colours[:, :3] = np.clip(sampled, 0, 255).astype(np.uint8)
    colours[~inside, :3] = FALLBACK_SKIN
    injury_vertices = sampled_injury & inside
    colours[injury_vertices, :3] = INJURY_COLOUR
    mesh.visual.vertex_colors = colours

    meta = {
        "textured": True,
        "texture_source": "photo-vertex-colours",
        "colour_sampled_vertices": int(inside.sum()),
        "injury_pixel_ratio": round(float(image_injury.mean()), 4),
        "injury_vertex_ratio": round(float(injury_vertices.mean()), 4),
        "injury_basis": "adaptive red contrast vs local skin; not a medical diagnosis",
    }
    return mesh, meta
