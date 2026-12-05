"""Silhouette-based hand geometry from a single photograph.

The mesh follows the **segmented outline of the hand in the image**, not a
landmark skeleton. Landmarks are used only to seed segmentation, set millimetre
scale and add a forearm when requested. The visible side is reported honestly:
a single view cannot prove both palm and dorsum.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon

FINGERTIPS = (4, 8, 12, 16, 20)
FINGER_PREVIOUS = (3, 7, 11, 15, 19)
PALM_KNUCKLES = (5, 9, 13, 17)


def landmark_pixels(screen_landmarks: list[object], width: int, height: int) -> np.ndarray:
    return np.array(
        [[point.x * width, point.y * height] for point in screen_landmarks],
        dtype=np.float64,
    )


def segment_hand(image_bgr: np.ndarray, screen_landmarks: list[object]) -> np.ndarray:
    """GrabCut seeded by the detected landmarks; keep the largest component."""
    height, width = image_bgr.shape[:2]
    points = landmark_pixels(screen_landmarks, width, height)
    padding = int(0.06 * max(width, height))
    x0 = max(0, int(points[:, 0].min()) - padding)
    x1 = min(width, int(points[:, 0].max()) + padding + 1)
    y0 = max(0, int(points[:, 1].min()) - padding)
    y1 = min(height, int(points[:, 1].max()) + padding + 1)

    mask = np.full((height, width), cv2.GC_PR_BGD, dtype=np.uint8)
    mask[:y0, :] = cv2.GC_BGD
    mask[y1:, :] = cv2.GC_BGD
    mask[:, :x0] = cv2.GC_BGD
    mask[:, x1:] = cv2.GC_BGD

    hull = cv2.convexHull(points.astype(np.float32).reshape(-1, 1, 2))
    cv2.fillConvexPoly(mask, hull.astype(np.int32), cv2.GC_PR_FGD)
    radius = max(4, int(0.012 * max(width, height)))
    for point in points:
        cv2.circle(mask, tuple(point.astype(int)), radius, cv2.GC_FGD, -1)

    background = np.zeros((1, 65), dtype=np.float64)
    foreground = np.zeros((1, 65), dtype=np.float64)
    cv2.grabCut(
        image_bgr, mask, None, background, foreground, 5, cv2.GC_INIT_WITH_MASK
    )
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("hand segmentation produced no foreground")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    result = (labels == largest).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    return cv2.morphologyEx(result, cv2.MORPH_CLOSE, kernel)


def _resample_closed(points: np.ndarray, spacing: float) -> np.ndarray:
    """Resample a closed polyline at approximately uniform arc-length spacing."""
    closed = np.vstack((points, points[:1]))
    segments = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    total = float(segments.sum())
    if total <= 1e-6:
        return points
    count = max(12, min(800, int(round(total / max(spacing, 0.5)))))
    cumulative = np.concatenate(([0.0], np.cumsum(segments)))
    targets = np.linspace(0.0, total, count, endpoint=False)
    sampled = []
    for target in targets:
        index = min(int(np.searchsorted(cumulative, target, side="right") - 1), len(segments) - 1)
        fraction = (target - cumulative[index]) / max(segments[index], 1e-9)
        sampled.append(closed[index] * (1 - fraction) + closed[index + 1] * fraction)
    return np.array(sampled)


def _prism(polygon: Polygon, height: float) -> trimesh.Trimesh:
    """Extrude a shapely polygon without optional triangulation packages."""
    rings = list(polygon.exterior.coords)[:-1]
    if len(rings) < 3:
        raise ValueError("hand outline has fewer than three points")
    lookup = {
        (round(float(x), 4), round(float(y), 4)): index
        for index, (x, y) in enumerate(rings)
    }
    triangles = []
    for triangle in constrained_delaunay_triangles(polygon).geoms:
        coords = list(triangle.exterior.coords)[:-1]
        if len(coords) != 3:
            continue
        try:
            triangles.append([lookup[(round(float(x), 4), round(float(y), 4))] for x, y in coords])
        except KeyError:
            continue
    if len(triangles) < 1:
        raise ValueError("hand outline could not be triangulated")

    count = len(rings)
    vertices = np.vstack(
        (
            np.column_stack((np.array(rings), np.zeros(count))),
            np.column_stack((np.array(rings), np.full(count, height))),
        )
    )
    top = np.array(triangles, dtype=int)
    bottom = top[:, ::-1]
    faces = [bottom, top + count]
    for index in range(count):
        next_index = (index + 1) % count
        faces.append(
            [
                [index, next_index, next_index + count],
                [index, next_index + count, index + count],
            ]
        )
    mesh = trimesh.Trimesh(
        vertices=vertices, faces=np.vstack([bottom, top + count, *faces[2:]])
    )
    mesh.fix_normals()
    return mesh


def build_silhouette_mesh(
    image_bgr: np.ndarray,
    screen_landmarks: list[object],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
) -> tuple[trimesh.Trimesh, dict, np.ndarray]:
    """Build a watertight extruded mesh matching the photo's hand silhouette."""
    height, width = image_bgr.shape[:2]
    points = landmark_pixels(screen_landmarks, width, height)
    hand_pixels = float(np.linalg.norm(points[12] - points[0]))
    if hand_pixels <= 1e-3:
        raise ValueError("degenerate hand landmarks")
    mask = segment_hand(image_bgr, screen_landmarks)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        raise ValueError("hand silhouette not found")
    contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(contour) < 100:
        raise ValueError("hand silhouette is too small")
    epsilon = {"draft": 0.006, "balanced": 0.003, "ultra": 0.0015}.get(detail, 0.003)
    simplified = cv2.approxPolyDP(contour, epsilon * cv2.arcLength(contour, True), True)
    spacing = {"draft": 6.0, "balanced": 3.5, "ultra": 2.0}.get(detail, 3.5)
    outline = _resample_closed(simplified.reshape(-1, 2).astype(float), spacing)
    polygon = Polygon(outline)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    if polygon.is_empty or polygon.area < 100:
        raise ValueError("invalid hand silhouette")

    scale = target_length_mm / hand_pixels
    thickness_pixels = 0.18 * hand_pixels
    mesh = _prism(polygon, thickness_pixels)

    if forearm_mm > 0:
        palm_direction = points[list(PALM_KNUCKLES)].mean(axis=0) - points[0]
        norm = np.linalg.norm(palm_direction)
        direction = -palm_direction / norm if norm > 1e-6 else np.array([0.0, -1.0])
        wrist = np.array([points[0][0], points[0][1], thickness_pixels / 2])
        direction_3d = np.array([direction[0], direction[1], 0.0])
        end = wrist + direction_3d * (forearm_mm / scale)
        radius = 0.13 * hand_pixels
        parts = [mesh]
        for fraction in (0.0, 0.5, 1.0):
            sphere = trimesh.creation.icosphere(
                subdivisions=2 if detail != "draft" else 1,
                radius=radius * (1.0 - 0.15 * fraction),
            )
            sphere.apply_translation(wrist + direction_3d * (forearm_mm / scale) * fraction)
            parts.append(sphere)
        parts.append(
            trimesh.creation.cylinder(
                radius=radius * 0.9,
                sections=16 if detail != "draft" else 8,
                segment=np.vstack((wrist, end)),
            )
        )
        mesh = trimesh.boolean.union(parts, engine="manifold")
        mesh.fix_normals()

    uv = np.column_stack(
        (mesh.vertices[:, 0] / width, 1.0 - mesh.vertices[:, 1] / height)
    )

    translate = np.eye(4)
    translate[0, 3] = -points[0, 0]
    translate[1, 3] = -points[0, 1]
    translate[2, 3] = -thickness_pixels / 2
    scale_matrix = np.diag((scale, -scale, scale, 1.0))
    mesh.apply_transform(scale_matrix @ translate)
    mesh.fix_normals()

    meta = {
        "engine": "photo-silhouette",
        "detail": detail if detail in ("draft", "balanced", "ultra") else "balanced",
        "landmarks": len(points),
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "target_length_mm": target_length_mm,
        "forearm_mm": forearm_mm,
        "silhouette_outline_points": int(len(outline)),
        "silhouette_area_px": int(cv2.contourArea(contour)),
        "thickness_mm": round(float(thickness_pixels * scale), 2),
    }
    return mesh, meta, uv


def classify_visible_side(
    image_rgb: np.ndarray, screen_landmarks: list[object]
) -> dict:
    """Best-effort palm/back hint from visible fingernails; never both sides."""
    height, width = image_rgb.shape[:2]
    points = landmark_pixels(screen_landmarks, width, height)
    hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV)
    value = hsv[:, :, 2].astype(float)
    saturation = hsv[:, :, 1].astype(float)
    hull = cv2.convexHull(points.astype(np.float32).reshape(-1, 1, 2))
    roi = np.zeros((height, width), dtype=np.uint8)
    cv2.fillConvexPoly(roi, hull.astype(np.int32), 1)
    valid = roi.astype(bool) & (value > 30) & (saturation > 15)
    baseline_value = float(np.median(value[valid])) if valid.any() else 128.0
    baseline_saturation = float(np.median(saturation[valid])) if valid.any() else 80.0

    radius = max(4, int(0.012 * max(width, height)))
    nail_votes = 0
    for tip, previous in zip(FINGERTIPS, FINGER_PREVIOUS, strict=True):
        direction = points[tip] - points[previous]
        norm = np.linalg.norm(direction)
        if norm < 1e-3:
            continue
        centre = points[tip] - direction / norm * radius * 1.2
        x, y = np.clip(centre.astype(int), (0, 0), (width - 1, height - 1))
        patch = slice(max(0, y - radius), min(height, y + radius)), slice(
            max(0, x - radius), min(width, x + radius)
        )
        if (value[patch].mean() > baseline_value + 35) and (
            saturation[patch].mean() < baseline_saturation - 20
        ):
            nail_votes += 1

    # Four of five visible nails is strong evidence of the dorsum. Fewer votes
    # are ambiguous (palm highlights, blisters), so we say unknown rather than
    # claim a side we cannot prove from one photograph.
    if nail_votes >= 4:
        return {
            "visible_side": "back",
            "side_confidence": "inferred-from-nails",
            "opposite_side": "estimated",
            "nail_votes": nail_votes,
        }
    return {
        "visible_side": "unknown",
        "side_confidence": "single-view-insufficient",
        "opposite_side": "estimated",
        "nail_votes": nail_votes,
    }
