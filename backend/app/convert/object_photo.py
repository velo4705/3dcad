"""Single-photo object reconstruction: silhouette inflation plus photo texture.

Generalises the hand approach to arbitrary objects: the subject is segmented
(with an alpha mask when the background was already removed), inflated into a
closed volumetric surface whose depth follows the apparent width, and textured
from the source photo. Depth and absolute scale are estimates from one view,
never measurements.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh

from app.convert.hand_silhouette import (
    DETAIL_RESOLUTION,
    inflate_hand,
    remove_border_background,
)
from app.convert.hand_texture import colourise_hand


def segment_subject(image_bgr: np.ndarray, alpha: np.ndarray | None = None) -> np.ndarray:
    """Segment the photographed object, preferring an alpha mask when present."""
    height, width = image_bgr.shape[:2]
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    if alpha is not None and alpha.shape[:2] == (height, width):
        return cv2.morphologyEx(alpha.astype(np.uint8), cv2.MORPH_CLOSE, kernel)

    if min(height, width) < 24:
        raise ValueError("image is too small to contain an object")
    if float(image_bgr.std()) < 4.0:
        # Uniform images make GrabCut's colour models degenerate and very slow.
        raise ValueError("image has no object to segment")

    mask = np.full((height, width), cv2.GC_PR_BGD, dtype=np.uint8)
    border = max(2, int(0.02 * min(height, width)))
    mask[:border, :] = cv2.GC_BGD
    mask[-border:, :] = cv2.GC_BGD
    mask[:, :border] = cv2.GC_BGD
    mask[:, -border:] = cv2.GC_BGD
    # The UI crops to the subject box, so the centre is the object.
    inset_x, inset_y = int(0.06 * width), int(0.06 * height)
    mask[inset_y : height - inset_y, inset_x : width - inset_x] = cv2.GC_PR_FGD
    cv2.ellipse(
        mask,
        (width // 2, height // 2),
        (max(4, width // 4), max(4, height // 4)),
        0,
        0,
        360,
        cv2.GC_FGD,
        -1,
    )

    background = np.zeros((1, 65), dtype=np.float64)
    foreground = np.zeros((1, 65), dtype=np.float64)
    cv2.setRNGSeed(0)
    cv2.grabCut(image_bgr, mask, None, background, foreground, 3, cv2.GC_INIT_WITH_MASK)
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    binary = remove_border_background(binary, image_bgr)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("no object silhouette found")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if int(stats[largest, cv2.CC_STAT_AREA]) < 0.01 * height * width:
        raise ValueError("no object silhouette found")
    result = (labels == largest).astype(np.uint8)
    return cv2.morphologyEx(result, cv2.MORPH_CLOSE, kernel)


def build_object_mesh(
    image_bgr: np.ndarray,
    mask: np.ndarray,
    *,
    detail: str = "balanced",
    target_length_mm: float = 200.0,
) -> tuple[trimesh.Trimesh, dict, np.ndarray]:
    """Inflate the object outline into a closed surface and carry exact UVs."""
    height, width = image_bgr.shape[:2]
    settings = DETAIL_RESOLUTION.get(detail, DETAIL_RESOLUTION["balanced"])
    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        raise ValueError("object silhouette is too small")
    pad = 6
    x0, x1 = max(0, xs.min() - pad), min(width, xs.max() + pad + 1)
    y0, y1 = max(0, ys.min() - pad), min(height, ys.max() + pad + 1)
    crop = mask[y0:y1, x0:x1]

    points = np.column_stack((xs, ys)).astype(float)
    centre = points.mean(axis=0)
    sample = points
    if len(sample) > 20000:
        sample = sample[np.linspace(0, len(sample) - 1, 20000).astype(int)]
    _, _, vectors = np.linalg.svd(sample - centre, full_matrices=False)
    axis = vectors[0]
    projected = (points - centre) @ axis
    length_px = float(projected.max() - projected.min())
    if length_px < 32:
        raise ValueError("object silhouette is too short")
    scale_mm = target_length_mm / length_px

    resolution = float(settings["long_side"])
    scale_xy = min(1.0, resolution / max(crop.shape))
    target_w = max(8, int(round(crop.shape[1] * scale_xy)))
    target_h = max(8, int(round(crop.shape[0] * scale_xy)))
    inside = cv2.distanceTransform(crop, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1 - crop, cv2.DIST_L2, 5)
    signed = cv2.resize(
        inside - outside, (target_w, target_h), interpolation=cv2.INTER_AREA
    )

    # One view cannot know depth: infer it from the apparent width.
    average_width_px = float(crop.sum()) / max(length_px, 1e-6)
    half_thickness = 0.55 * average_width_px * scale_xy
    mesh = inflate_hand(
        None,
        half_thickness,
        float(settings["z_scale"]),
        signed=signed,
        refine=1 if detail == "ultra" else 0,
    )

    mesh.vertices[:, 0] = mesh.vertices[:, 0] / scale_xy + x0
    mesh.vertices[:, 1] = mesh.vertices[:, 1] / scale_xy + y0
    mesh.vertices[:, 2] = mesh.vertices[:, 2] / scale_xy

    uv = np.column_stack(
        (mesh.vertices[:, 0] / width, 1.0 - mesh.vertices[:, 1] / height)
    )

    translate = np.eye(4)
    translate[0, 3] = -centre[0]
    translate[1, 3] = -centre[1]
    mesh.apply_transform(np.diag((scale_mm, -scale_mm, scale_mm, 1.0)) @ translate)
    mesh.fix_normals()

    meta = {
        "engine": "photo-volume",
        "subject": "object",
        "detail": detail if detail in DETAIL_RESOLUTION else "balanced",
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "target_length_mm": target_length_mm,
        "scale_source": "target-length-assumed",
        "depth_source": "estimated-from-silhouette",
        "silhouette_area_px": int(crop.sum()),
        "volume_resolution": [target_w, target_h],
        "thickness_mm": round(float(2 * average_width_px * scale_mm), 2),
    }
    return mesh, meta, uv


def reconstruct_object(
    images: list[np.ndarray],
    alphas: list[np.ndarray | None],
    *,
    detail: str = "balanced",
    target_length_mm: float = 200.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Build a textured object surface from the first usable photo."""
    for index, image in enumerate(images):
        alpha = alphas[index] if index < len(alphas) else None
        try:
            mask = segment_subject(image, alpha)
            mesh, meta, vertex_uv = build_object_mesh(
                image, mask, detail=detail, target_length_mm=target_length_mm
            )
        except (ValueError, RuntimeError):
            continue
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        mesh, texture_meta = colourise_hand(
            mesh,
            image_rgb=image_rgb,
            target_length_mm=target_length_mm,
            vertex_uv=vertex_uv,
            source_mask=mask,
            roi_mask=mask,
        )
        meta.update({
            "input_images": len(images),
            "source_image": index,
            "visible_side": "unknown",
            "side_confidence": "single-photo",
            "opposite_side": "estimated",
            "side_note": (
                "Single-photo object input: only the photographed side is "
                "observed; the hidden surface is estimated."
            ),
            "accuracy_percent": round(
                100.0 * float(texture_meta.get("texture_coverage", 0.0)), 1
            ),
            "accuracy_basis": (
                "texture coverage; heuristic, not a validated 3D accuracy metric"
            ),
            **texture_meta,
        })
        return mesh, meta
    raise ValueError("no object found in the uploaded photos")
