"""Project an actual source photo texture onto a landmark-fitted hand mesh.

No learned view synthesis: a least-squares affine camera maps MediaPipe world
landmarks to image pixels. The source image is embedded in the GLB as a PBR
base-colour texture, so the exact photographed tones — including burns, bruises
and other visible spots — remain visible on the mesh. Redder-than-local-skin
regions are *reported* separately for visual triage; they never overwrite the
photo texture.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh
from PIL import Image
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

FALLBACK_SKIN = np.array([205, 168, 145], dtype=np.uint8)
# Lund-Browder assigns the whole hand 2.5% of body surface: 1.25% palmar and
# 1.25% dorsal. The palmar method instead treats palm + fingers as ~1%. These
# are clinical conventions applied to a measured fraction, never a clinical
# measurement by this tool.
HAND_TBSA_REFERENCE_PERCENT = 1.25
# The photographed side is only one face of the 3D part. Following the
# product's cube-like assumption, one side is 1/6 of the part's surface, so a
# burn covering the whole visible side is ~16% of the part, not 50%.
PHOTOGRAPHED_SIDE_SHARE = 1.0 / 6.0
# Colour alone cannot establish burn depth or clinical severity, so the band
# below is only a documented summary of redness and darkening.
BURN_SEVERITY_BASIS = (
    "colour heuristic: severity from the core (most-deviant) colour versus the "
    "hand's own skin; burn depth and clinical severity cannot be determined from colour"
)
# Appearance-only degree impression (BMJ ABC of burns): depth in clinic also
# needs blanching, sensation and pin-prick bleeding, none of which a photo
# contains. Red-only patches are therefore reported indeterminate unless the
# deviation is faint (< 0.9), where superficial erythema is the best fit.
DEGREE_BASIS = (
    "appearance-only degree impression from colour evidence shares "
    "(char/pale/red-only); blanching, sensation and bleeding are not in a "
    "photo, so red-only patches are indeterminate unless faint"
)


def injury_area_metrics(
    mesh: trimesh.Trimesh,
    flagged: np.ndarray,
    *,
    visible: np.ndarray | None = None,
    hand_reference_percent: float | None = None,
    segment_surface_percent: float | None = None,
    segment_id: str | None = None,
) -> dict:
    """Flagged surface area and an explicitly illustrative TBSA fraction.

    Areas come from the reconstructed mesh in millimetres, so they are real
    measurements of the photographed surface. The TBSA number is only the
    measured fraction multiplied by a hand-size convention; it is not a
    clinical estimate.
    """
    face_fraction = flagged.astype(float)[mesh.faces].mean(axis=1)
    areas = mesh.area_faces
    if visible is not None:
        face_visible = visible[mesh.faces].all(axis=1)
    else:
        face_visible = np.ones(len(mesh.faces), dtype=bool)
    visible_area = float(areas[face_visible].sum())
    flagged_area = float((areas * face_fraction * face_visible).sum())
    ratio = flagged_area / max(visible_area, 1e-9)
    total_area = float(areas.sum())
    observed_fraction = visible_area / max(total_area, 1e-9)
    meta = {
        "injury_area_cm2": round(flagged_area / 100.0, 2),
        "injury_visible_area_cm2": round(visible_area / 100.0, 2),
        "injury_surface_ratio": round(ratio, 4),
        "observed_surface_fraction": round(observed_fraction, 4),
        "estimated_surface_fraction": round(1.0 - observed_fraction, 4),
    }
    if segment_surface_percent is not None:
        # Anatomical surface segment (Lund--Browder): the photographed surface
        # is the segment surface itself, so TBSA = fraction x surface %.
        # With no declared visible side the whole part was measured, which is
        # two surfaces.
        factor = segment_surface_percent if visible is not None else 2 * segment_surface_percent
        meta["tbsa_illustrative_percent"] = round(ratio * factor, 4)
        meta["tbsa_visible_surface_percent"] = round(
            ratio * segment_surface_percent, 4
        )
        meta["tbsa_note"] = (
            "illustrative only: photographed-surface fraction × "
            f"Lund-Browder segment {segment_id or 'surface'} = "
            f"{segment_surface_percent}% TBSA for this surface; "
            "exclude superficial erythema (first-degree redness) from TBSA per "
            "BMJ ABC of burns; not a clinical TBSA estimate"
        )
    elif hand_reference_percent is not None:
        # Only the photographed side was measured when ``visible`` is given;
        # convert it to a share of the whole part before applying the hand's
        # whole-body reference (2 x the per-surface figure).
        part_ratio = (
            ratio * PHOTOGRAPHED_SIDE_SHARE if visible is not None else ratio
        )
        # Hand-only burns are small percentages by design (max ~0.42%), so
        # round to 4 decimals: 3 would collapse real values to 0.000%.
        meta["tbsa_illustrative_percent"] = round(
            part_ratio * 2 * hand_reference_percent, 4
        )
        meta["tbsa_visible_surface_percent"] = round(
            ratio * hand_reference_percent, 4
        )
        meta["tbsa_note"] = (
            "illustrative only: photographed-side fraction × "
            f"{PHOTOGRAPHED_SIDE_SHARE:.4f} of the part × "
            f"Lund-Browder hand = {2 * hand_reference_percent}% total; "
            "exclude superficial erythema (first-degree redness) from TBSA per "
            "BMJ ABC of burns; colour triage cannot reliably separate it from "
            "superficial partial-thickness burns; "
            "not a clinical TBSA estimate"
        )
    return meta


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


def primary_uv_bbox(
    screen_landmarks: list[object], width: int, height: int
) -> tuple[float, float, float, float]:
    """Normalised UV bounds (u0, v0, u1, v1) of a detected hand."""
    xs = [point.x for point in screen_landmarks]
    ys = [point.y for point in screen_landmarks]
    return (min(xs), 1.0 - max(ys), max(xs), 1.0 - min(ys))


def _map_underside_to_second_view(
    vertex_uv: np.ndarray,
    mesh: trimesh.Trimesh,
    primary: tuple[float, float, float, float],
    secondary: tuple[float, float, float, float],
) -> np.ndarray:
    """Texture the hidden surface from a second detected hand view.

    Assignment of which view is palm and which is dorsum is inferred, not
    proven, so callers must label it as such.
    """
    mapped = vertex_uv.copy()
    underside = mesh.vertices[:, 2] < 0
    if not underside.any():
        return mapped
    width_u = max(primary[2] - primary[0], 1e-6)
    height_v = max(primary[3] - primary[1], 1e-6)
    local_u = (vertex_uv[:, 0] - primary[0]) / width_u
    local_v = (vertex_uv[:, 1] - primary[1]) / height_v
    mapped[underside, 0] = secondary[0] + local_u[underside] * (secondary[2] - secondary[0])
    mapped[underside, 1] = secondary[1] + local_v[underside] * (secondary[3] - secondary[1])
    return mapped


def injury_mask(image_rgb: np.ndarray, roi: np.ndarray | None = None) -> np.ndarray:
    """Flag regions whose colour departs from the hand's own skin.

    Uses the detected hand itself as the colour baseline so dark skin tones
    and ordinary shadows are not mislabelled as injuries. Do not use absolute
    darkness as evidence - it unfairly flags darker skin. Burn tissue can be
    red, black/charred, pale/white or purple, so any of those departures is
    accepted; thin structures such as creases are removed by shape coherence.
    This remains a colour heuristic only.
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

    baseline_redness = float(np.median(redness[valid]))
    baseline_value = float(np.median(value[valid]))
    baseline_saturation = float(np.median(saturation[valid]))

    # Red / deep-red tissue. Deep burns can share the baseline hue (the hand is
    # already red), so redness contrast - not a hue drop - is the criterion.
    # The value floor is low on purpose: deep burns are often darker than
    # healthy skin.
    red = (
        (redness >= baseline_redness + 30)
        & (saturation >= 40)
        & (value >= baseline_value * 0.35)
    )
    # Charred / necrotic tissue: much darker than this hand's own skin, and
    # neutral. Plain darkness is not evidence - it would flag shadows and
    # darker skin.
    dark = (value <= 0.4 * baseline_value) & (saturation <= 0.95 * baseline_saturation)
    # Pale / white tissue (blisters, eschar): desaturated but not shadowed.
    pale = (
        (saturation <= 0.35 * baseline_saturation)
        & (value >= 0.9 * baseline_value)
        & (value <= 1.45 * baseline_value)
    )
    # Purple / cyanotic tissue.
    purple = (hue >= 110) & (hue <= 170) & (saturation >= 50)

    candidate = ((red | dark | pale | purple) & region).astype(np.uint8)
    # Burns are coherent, mottled patches: bridge their gaps first, then drop
    # thin structures such as creases, finger edges and highlights.
    candidate = cv2.morphologyEx(
        candidate, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    )
    candidate = cv2.morphologyEx(
        candidate, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    )

    count, labels, stats, _ = cv2.connectedComponentsWithStats(candidate, 8)
    minimum_area = max(100, int(0.003 * region.sum()))
    keep = [
        index
        for index in range(1, count)
        if stats[index, cv2.CC_STAT_AREA] >= minimum_area
    ]
    return np.isin(labels, keep)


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


def _rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert an RGB triple (0-255) to CIELAB (D65), one pixel."""
    rgb = np.asarray(rgb, dtype=np.float64).reshape(1, 3) / 255.0
    linear = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    matrix = np.array(
        [
            [0.4124, 0.3576, 0.1805],
            [0.2126, 0.7152, 0.0722],
            [0.0193, 0.1192, 0.9505],
        ]
    )
    xyz = linear @ matrix.T
    white = np.array([0.95047, 1.0, 1.08883])
    ratio = xyz / white

    def f(values: np.ndarray) -> np.ndarray:
        return np.where(values > 0.008856, np.cbrt(values), 7.787 * values + 16 / 116)

    lab = f(ratio) * np.array([116.0, 500.0, 200.0])
    lab[:, 0] -= 16.0
    return lab[0]


def _delta_e(lab_a: np.ndarray, lab_b: np.ndarray) -> float:
    """CIE76 colour difference between two Lab colours."""
    return float(np.linalg.norm(np.asarray(lab_a) - np.asarray(lab_b)))


def _erythema_index(rgb: np.ndarray) -> float:
    """Log red/green reflectance ratio (Dawson-style erythema proxy)."""
    red, green = float(rgb[0]), float(rgb[1])
    return round(float(np.log10((red + 1.0) / (green + 1.0))), 3)


def burn_colour_stats(
    image_rgb: np.ndarray,
    flagged: np.ndarray,
    roi: np.ndarray | None = None,
) -> dict:
    """Summarise flagged-tissue pixel colours against the hand's own skin.

    Exposes the actual RGB/HSV values so a person can see *why* a region was
    flagged, instead of trusting one opaque ratio. The severity band is the
    documented colour heuristic in ``BURN_SEVERITY_BASIS``: colour cannot
    establish burn depth or clinical severity.
    """
    hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV).astype(float)
    region = roi if roi is not None else np.ones(image_rgb.shape[:2], dtype=bool)
    flagged = flagged & region
    skin = region & ~flagged & (hsv[:, :, 2] > 30) & (hsv[:, :, 1] > 15)

    rgb = image_rgb.astype(float)

    def rgb_mean(mask: np.ndarray) -> list[float]:
        return np.round(rgb[mask].mean(axis=0), 1).tolist()

    def hsv_mean(mask: np.ndarray) -> list[float]:
        mean = hsv[mask].mean(axis=0)
        # OpenCV hue is 0-179; report degrees for readability.
        return [round(float(mean[0]) * 2.0, 1), round(float(mean[1]), 1), round(float(mean[2]), 1)]

    if not skin.any():
        return {
            "severity": "none",
            "degree_impression": "none",
            "degree_basis": DEGREE_BASIS,
            "severity_basis": BURN_SEVERITY_BASIS,
            "flagged_pixels": int(flagged.sum()),
        }
    if not flagged.any():
        # Keep the skin baseline so a pointer readout can still compare colours.
        return {
            "severity": "none",
            "degree_impression": "none",
            "degree_basis": DEGREE_BASIS,
            "severity_basis": BURN_SEVERITY_BASIS,
            "skin_rgb": rgb_mean(skin),
            "skin_hsv": hsv_mean(skin),
            "dark_neutral_share": 0.0,
            "pale_blister_share": 0.0,
            "flagged_pixels": 0,
        }

    redness = rgb[:, :, 0] - (rgb[:, :, 1] + rgb[:, :, 2]) / 2
    skin_redness = float(redness[skin].mean())
    skin_value = float(hsv[:, :, 2][skin].mean())
    skin_saturation = float(hsv[:, :, 1][skin].mean())
    skin_hue = float(hsv[:, :, 0][skin].mean())
    flagged_redness = float(redness[flagged].mean())
    redness_delta = flagged_redness - skin_redness
    value_ratio = float(
        hsv[:, :, 2][flagged].mean() / max(skin_value, 1e-9)
    )
    saturation_ratio = float(
        hsv[:, :, 1][flagged].mean() / max(skin_saturation, 1e-9)
    )
    hue_shift = abs(float(hsv[:, :, 0][flagged].mean()) - skin_hue)
    hue_shift = min(hue_shift, 180.0 - hue_shift)
    # Severity keys off the core colour: the most-deviant tissue present
    # (97.5th percentile per-pixel deviation), not the average - a mixed burn
    # must not average its charred centre away, and a plain red flesh burn
    # (core ~1.0-1.2 on real samples) stays moderate instead of severe.
    flagged_hue_shift = np.abs(hsv[:, :, 0][flagged] - skin_hue)
    flagged_hue_shift = np.minimum(flagged_hue_shift, 180.0 - flagged_hue_shift)
    deviation_pixels = np.maximum.reduce(
        [
            np.maximum(redness[flagged] - skin_redness, 0.0) / 45.0,
            np.maximum(0.0, 1.0 - hsv[:, :, 2][flagged] / max(skin_value, 1e-9)) / 0.45,
            np.maximum(
                0.0, 1.0 - hsv[:, :, 1][flagged] / max(skin_saturation, 1e-9)
            )
            / 0.5,
            flagged_hue_shift / 25.0,
        ]
    )
    deviation = float(np.percentile(deviation_pixels, 85)) if deviation_pixels.size else 0.0
    core_deviation = (
        float(np.percentile(deviation_pixels, 97.5)) if deviation_pixels.size else 0.0
    )
    # Core colour: median RGB of the top 5% most-deviant flagged pixels.
    if deviation_pixels.size:
        cutoff = float(np.percentile(deviation_pixels, 95))
        core_rgb = np.round(
            np.median(rgb[flagged][deviation_pixels >= cutoff], axis=0), 1
        ).tolist()
    else:
        core_rgb = []
    if core_deviation >= 1.5:
        severity = "severe"
    elif core_deviation >= 0.9:
        severity = "moderate"
    else:
        severity = "mild"
    # Degree impression from evidence shares inside the flagged region,
    # relative to this hand's own skin medians (same definitions as the
    # imported-model triage).
    skin_value_median = float(np.median(hsv[:, :, 2][skin]))
    skin_saturation_median = float(np.median(hsv[:, :, 1][skin]))
    dark_texels = flagged & (hsv[:, :, 2] < 0.45 * skin_value_median) & (
        hsv[:, :, 1] < 0.8 * skin_saturation_median
    )
    pale_texels = flagged & (hsv[:, :, 1] < 0.65 * skin_saturation_median) & (
        hsv[:, :, 2] > 1.15 * skin_value_median
    )
    dark_share = float(dark_texels.sum()) / max(int(flagged.sum()), 1)
    pale_share = float(pale_texels.sum()) / max(int(flagged.sum()), 1)
    if dark_share >= 0.15:
        degree = "third"
    elif pale_share >= 0.01:
        degree = "second"
    elif core_deviation < 0.9:
        degree = "first"
    else:
        degree = "indeterminate"
    skin_lab = _rgb_to_lab(np.array(rgb_mean(skin)))
    core_lab = _rgb_to_lab(np.array(core_rgb)) if core_rgb else skin_lab
    return {
        "severity": severity,
        "degree_impression": degree,
        "degree_basis": DEGREE_BASIS,
        "dark_neutral_share": round(dark_share, 4),
        "pale_blister_share": round(pale_share, 4),
        "severity_basis": BURN_SEVERITY_BASIS,
        "skin_rgb": rgb_mean(skin),
        "skin_hsv": hsv_mean(skin),
        "flagged_rgb": rgb_mean(flagged),
        "flagged_hsv": hsv_mean(flagged),
        "core_delta_e": round(_delta_e(core_lab, skin_lab), 1),
        "erythema_index_core": _erythema_index(np.array(core_rgb, dtype=float))
        if core_rgb
        else _erythema_index(np.array(rgb_mean(skin), dtype=float)),
        "erythema_index_skin": _erythema_index(np.array(rgb_mean(skin), dtype=float)),
        "redness_delta": round(redness_delta, 1),
        "value_ratio": round(value_ratio, 3),
        "saturation_ratio": round(saturation_ratio, 3),
        "hue_shift": round(hue_shift, 1),
        "severity_deviation_p85": round(deviation, 3),
        "severity_core_deviation": round(core_deviation, 3),
        "core_rgb": [round(float(value), 1) for value in core_rgb],
        "flagged_pixels": int(flagged.sum()),
    }


def colourise_hand(
    mesh: trimesh.Trimesh,
    *,
    image_rgb: np.ndarray,
    target_length_mm: float,
    world_landmarks: list[object] | None = None,
    screen_landmarks: list[object] | None = None,
    vertex_uv: np.ndarray | None = None,
    secondary_uv_bbox: tuple[float, float, float, float] | None = None,
    source_mask: np.ndarray | None = None,
    roi_mask: np.ndarray | None = None,
    hand_reference_percent: float | None = None,
    segment_surface_percent: float | None = None,
    segment_id: str | None = None,
) -> tuple[trimesh.Trimesh, dict]:
    """Embed the source photo as a UV base-colour texture on the hand mesh.

    The photo is pasted unchanged into a skin-colour padded canvas. Padding
    keeps extrapolated forearm vertices neutral instead of sampling background.
    Injury detection only reports metadata; it never replaces source pixels.

    Landmarks are only needed when ``vertex_uv`` is absent; a silhouette mesh
    can pass exact UVs plus an explicit ``roi_mask`` instead.
    """
    height, width = image_rgb.shape[:2]
    untextured_hidden = np.zeros(len(mesh.vertices), dtype=bool)
    if vertex_uv is None:
        if world_landmarks is None or screen_landmarks is None:
            raise ValueError("world and screen landmarks are required without exact UVs")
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
    else:
        projected = np.zeros((len(mesh.vertices), 2))
    if vertex_uv is not None:
        # Silhouette meshes carry exact image UVs; sample the same pixels for
        # texture and injury metadata so the flag matches what is visible.
        if secondary_uv_bbox is not None:
            if screen_landmarks is None:
                raise ValueError("a second view requires screen landmarks")
            vertex_uv = _map_underside_to_second_view(
                vertex_uv,
                mesh,
                primary_uv_bbox(screen_landmarks, width, height),
                secondary_uv_bbox,
            )
        else:
            # Without a second view the hidden side would sample the very same
            # pixels as the photographed side, i.e. a mirror. Leave it plain
            # white instead so unobserved surface is never presented as seen.
            untextured_hidden = mesh.vertices[:, 2] < 0
        sample_x = np.clip(vertex_uv[:, 0], 0.0, 1.0) * width
        sample_y = np.clip(1.0 - vertex_uv[:, 1], 0.0, 1.0) * height
    else:
        sample_x, sample_y = projected[:, 0], projected[:, 1]

    if roi_mask is not None:
        roi = np.asarray(roi_mask, dtype=bool)
        if roi.shape[:2] != image_rgb.shape[:2]:
            raise ValueError("roi mask does not match the image")
    elif screen_landmarks is not None:
        roi = landmark_roi(screen_landmarks, width, height)
    else:
        roi = np.ones(image_rgb.shape[:2], dtype=bool)
    if source_mask is not None and source_mask.shape[:2] == image_rgb.shape[:2]:
        # The landmark hull also covers gaps between fingers; assess tissue
        # inside the segmented hand only.
        roi = roi & source_mask.astype(bool)
    image_injury = injury_mask(image_rgb, roi)
    # Nearest-neighbour lookup instead of cv2.remap: volumetric meshes can have
    # more than SHRT_MAX vertices, which remap rejects.
    sample_xi = np.clip(np.round(sample_x).astype(int), 0, width - 1)
    sample_yi = np.clip(np.round(sample_y).astype(int), 0, height - 1)
    sampled_injury = image_injury[sample_yi, sample_xi]
    inside = (
        (sample_x >= 0) & (sample_x < width)
        & (sample_y >= 0) & (sample_y < height)
    )
    observed = ~untextured_hidden
    injury_vertices = sampled_injury & inside & observed
    if source_mask is not None and source_mask.shape[:2] == image_rgb.shape[:2]:
        in_subject = source_mask[sample_yi, sample_xi].astype(bool)
    else:
        in_subject = np.ones(len(sample_xi), dtype=bool)
    # Coverage is measured on the surface that was actually seen; the hidden
    # side is reported separately as estimated by observed_surface_fraction.
    texture_coverage = float(
        (inside & in_subject & observed).sum() / max(int(observed.sum()), 1)
    )

    hsv = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2HSV)
    valid_skin = roi & (hsv[:, :, 2] > 30) & (hsv[:, :, 1] > 15)
    skin = (
        np.median(image_rgb[valid_skin], axis=0).astype(np.uint8)
        if valid_skin.any()
        else FALLBACK_SKIN
    )
    padding = max(24, int(0.2 * max(width, height)))
    canvas_width = width + 2 * padding
    canvas_height = height + 2 * padding
    canvas = np.empty((canvas_height, canvas_width, 3), dtype=np.uint8)
    canvas[:] = skin
    texture_rgb = image_rgb
    if source_mask is not None and source_mask.shape[:2] == image_rgb.shape[:2]:
        # Never embed the scene behind the hand; boundary UVs get skin instead.
        texture_rgb = image_rgb.copy()
        texture_rgb[~source_mask.astype(bool)] = skin
    canvas[padding:padding + height, padding:padding + width] = texture_rgb
    if untextured_hidden.any():
        # Plain white patch in the padding for the never-photographed side.
        canvas[:padding, :padding] = 255

    if vertex_uv is not None:
        pixel_x = np.clip(vertex_uv[:, 0], 0.0, 1.0) * width
        pixel_y = np.clip(1.0 - vertex_uv[:, 1], 0.0, 1.0) * height
    else:
        pixel_x, pixel_y = projected[:, 0], projected[:, 1]
    if untextured_hidden.any():
        pixel_x = np.where(untextured_hidden, -padding / 2, pixel_x)
        pixel_y = np.where(untextured_hidden, -padding / 2, pixel_y)
    u = np.clip((pixel_x + padding) / max(canvas_width - 1, 1), 0.0, 1.0)
    v = np.clip(1.0 - (pixel_y + padding) / max(canvas_height - 1, 1), 0.0, 1.0)
    uv = np.column_stack((u, v))

    # Emissive overlay: only flagged tissue glows, with a soft halo. It shares
    # the photo's UV space, so the viewer highlights the burn without any
    # extra 3D code, and the hidden side (mapped to the white pad) stays dark.
    glow = np.zeros_like(canvas)
    if image_injury.any():
        halo = cv2.GaussianBlur(image_injury.astype(np.float32), (0, 0), 3.0)
        halo = np.clip(halo * 1.8, 0.0, 1.0)
        glow_patch = (halo[:, :, None] * np.array([255.0, 255.0, 255.0])).astype(np.uint8)
        glow[padding:padding + height, padding:padding + width] = glow_patch

    material = PBRMaterial(
        name="source-photo",
        baseColorFactor=[1.0, 1.0, 1.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=0.9,
        baseColorTexture=Image.fromarray(canvas),
        emissiveTexture=Image.fromarray(glow),
        emissiveFactor=[0.45, 0.45, 0.45],
        doubleSided=True,
    )
    mesh.visual = TextureVisuals(uv=uv, material=material)

    vertex_ratio = float(injury_vertices.mean())
    roi_ratio = float(image_injury.sum() / max(int(roi.sum()), 1))
    injury_flag = "possible" if max(vertex_ratio, roi_ratio) >= 0.02 else "none"
    meta = {
        "textured": True,
        "texture_source": "photo-uv-silhouette" if vertex_uv is not None else "photo-uv",
        "texture_preserves_source_pixels": True,
        "background_masked": source_mask is not None,
        "paired_views": secondary_uv_bbox is not None,
        "hidden_side": (
            "second-view"
            if secondary_uv_bbox is not None
            else "untextured-white"
            if untextured_hidden.any()
            else "not-applicable"
        ),
        # UV corner that only the untextured hidden side samples; the viewer
        # uses it to avoid reporting colour values for surface never seen.
        # Reported in the exported GLB's UV space (glTF flips V on export),
        # which is the convention the viewer samples.
        "hidden_uv_bbox": (
            [
                0.0,
                0.0,
                round(padding / max(canvas_width - 1, 1), 4),
                round(padding / max(canvas_height - 1, 1), 4),
            ]
            if untextured_hidden.any()
            else None
        ),
        "pair_note": (
            "hidden surface textured from the second detected hand view; "
            "front/back assignment is inferred"
            if secondary_uv_bbox is not None
            else "hidden surface left untextured (white); the photographed side "
            "is never mirrored onto it"
            if untextured_hidden.any()
            else None
        ),
        "texture_size": [canvas_width, canvas_height],
        "uv_padding_px": padding,
        "colour_sampled_vertices": int(inside.sum()),
        "injury_pixel_ratio": round(float(image_injury.mean()), 4),
        "injury_vertex_ratio": round(vertex_ratio, 4),
        # Relative to the hand region, not the whole frame. A 2% coherent red
        # patch is the reporting floor; ordinary dark skin and creases stay
        # below it, and anything smaller is reported as "none".
        "injury_roi_ratio": round(roi_ratio, 4),
        "injury_flag": injury_flag,
        "injury_basis": "adaptive red contrast vs local skin; not a medical diagnosis",
        "injury_confidence": "heuristic-not-validated",
        "analysis_mode": "manual",
        # Grade colour only for patches that pass the same 2% reporting floor,
        # so the severity never contradicts injury_flag.
        "burn_colour": burn_colour_stats(
            image_rgb,
            image_injury if injury_flag == "possible" else np.zeros_like(image_injury),
            roi,
        ),
        "texture_coverage": round(texture_coverage, 4),
        **injury_area_metrics(
            mesh,
            injury_vertices,
            visible=mesh.vertices[:, 2] >= 0,
            hand_reference_percent=hand_reference_percent,
            segment_surface_percent=segment_surface_percent,
            segment_id=segment_id,
        ),
    }
    return mesh, meta
