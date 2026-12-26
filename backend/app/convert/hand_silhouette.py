"""Volumetric hand surface from a single photograph.

The mesh follows the **segmented outline of the hand in the image** and is
inflated into a smooth closed surface whose local thickness follows the
distance to that outline: thick through the palm, thinner through fingers and
at the edges. Landmarks seed segmentation and set millimetre scale. The visible
side is reported honestly: a single view cannot prove both palm and dorsum.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh
from scipy.ndimage import map_coordinates
from skimage.measure import marching_cubes

FINGERTIPS = (4, 8, 12, 16, 20)
FINGER_PREVIOUS = (3, 7, 11, 15, 19)
PALM_KNUCKLES = (5, 9, 13, 17)

DETAIL_RESOLUTION = {
    "draft": {"long_side": 160, "z_scale": 1.0},
    "balanced": {"long_side": 224, "z_scale": 1.3},
    "ultra": {"long_side": 288, "z_scale": 1.6},
}


def landmark_pixels(screen_landmarks: list[object], width: int, height: int) -> np.ndarray:
    return np.array(
        [[point.x * width, point.y * height] for point in screen_landmarks],
        dtype=np.float64,
    )


def forearm_frame(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """Return wrist origin, forearm direction, perpendicular and half-width."""
    wrist = points[0]
    palm = points[list(PALM_KNUCKLES)].mean(axis=0)
    direction = wrist - palm
    norm = float(np.linalg.norm(direction))
    if norm <= 1e-6:
        direction = np.array([0.0, 1.0])
    else:
        direction = direction / norm
    perpendicular = np.array([-direction[1], direction[0]])
    knuckle_width = float(np.linalg.norm(points[5] - points[17]))
    half_width = max(6.0, 0.40 * knuckle_width)
    return wrist, direction, perpendicular, half_width


def remove_border_background(binary: np.ndarray, image_bgr: np.ndarray) -> np.ndarray:
    """Remove background-coloured regions connected to the image border.

    GrabCut can accept the white/grey gaps between spread fingers, or the
    scene around a limb, as foreground. Those regions are connected to the
    border, so they can be removed by colour.
    """
    border = np.vstack((image_bgr[0], image_bgr[-1], image_bgr[:, 0], image_bgr[:, -1]))
    background_colour = np.median(border, axis=0)
    difference = np.linalg.norm(image_bgr.astype(float) - background_colour, axis=2)
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    background_like = (difference < 24) & ((hsv[:, :, 1] < 50) | (hsv[:, :, 2] < 80))
    count, labels, _, _ = cv2.connectedComponentsWithStats(background_like.astype(np.uint8), 8)
    border_labels = np.unique(
        np.concatenate((labels[0], labels[-1], labels[:, 0], labels[:, -1]))
    )
    border_labels = border_labels[border_labels != 0]
    binary[np.isin(labels, border_labels)] = 0
    return binary


def edge_distance(
    origin: np.ndarray, direction: np.ndarray, width: int, height: int
) -> float:
    """Distance from an interior point to the image border along a direction."""
    distances: list[float] = []
    for value, delta, limit in (
        (float(origin[0]), float(direction[0]), width - 1),
        (float(origin[1]), float(direction[1]), height - 1),
    ):
        if delta > 1e-6:
            distances.append((limit - value) / delta)
        elif delta < -1e-6:
            distances.append((0.0 - value) / delta)
    return min(distances) if distances else 0.0


def segment_hand(
    image_bgr: np.ndarray,
    screen_landmarks: list[object],
    *,
    forearm_ratio: float = 0.0,
) -> np.ndarray:
    """GrabCut seeded by the detected landmarks; keep the largest component.

    ``forearm_ratio`` enables forearm segmentation beyond the wrist. The seed
    corridor reaches the frame edge so the whole visible forearm is available;
    the requested maximum is applied after measurement, as a cap.
    """
    height, width = image_bgr.shape[:2]
    points = landmark_pixels(screen_landmarks, width, height)
    hand_pixels = float(np.linalg.norm(points[12] - points[0]))
    wrist, direction, perpendicular, half_width = forearm_frame(points)
    corridor = None
    if forearm_ratio > 0 and hand_pixels > 1e-3:
        to_edge = edge_distance(wrist, direction, width, height) + half_width
        length = min(
            max(to_edge, forearm_ratio * hand_pixels), 6.0 * hand_pixels
        )
        end = wrist + direction * length
        corridor = np.array(
            [
                wrist + perpendicular * half_width,
                end + perpendicular * half_width,
                end - perpendicular * half_width,
                wrist - perpendicular * half_width,
            ],
            dtype=np.float32,
        )

    padding = int(0.06 * max(width, height))
    seed_points = points if corridor is None else np.vstack((points, corridor))
    x0 = max(0, int(seed_points[:, 0].min()) - padding)
    x1 = min(width, int(seed_points[:, 0].max()) + padding + 1)
    y0 = max(0, int(seed_points[:, 1].min()) - padding)
    y1 = min(height, int(seed_points[:, 1].max()) + padding + 1)

    mask = np.full((height, width), cv2.GC_PR_BGD, dtype=np.uint8)
    mask[:y0, :] = cv2.GC_BGD
    mask[y1:, :] = cv2.GC_BGD
    mask[:, :x0] = cv2.GC_BGD
    mask[:, x1:] = cv2.GC_BGD

    hull = cv2.convexHull(points.astype(np.float32).reshape(-1, 1, 2))
    cv2.fillConvexPoly(mask, hull.astype(np.int32), cv2.GC_PR_FGD)
    if corridor is not None:
        cv2.fillConvexPoly(mask, corridor.astype(np.int32), cv2.GC_PR_FGD)
    radius = max(4, int(0.012 * max(width, height)))
    for point in points:
        cv2.circle(mask, tuple(point.astype(int)), radius, cv2.GC_FGD, -1)

    background = np.zeros((1, 65), dtype=np.float64)
    foreground = np.zeros((1, 65), dtype=np.float64)
    # GrabCut's GMM initialisation uses OpenCV's global RNG; seed it so the
    # same photo always yields the same silhouette.
    cv2.setRNGSeed(0)
    cv2.grabCut(
        image_bgr, mask, None, background, foreground, 5, cv2.GC_INIT_WITH_MASK
    )
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)

    # GrabCut can keep background that resembles skin outside the hand. The
    # landmark hull, slightly expanded for tissue, is a hard spatial bound.
    hand_box = np.zeros((height, width), dtype=np.uint8)
    bound_points = points if corridor is None else np.vstack((points, corridor))
    bound_hull = cv2.convexHull(bound_points.astype(np.float32).reshape(-1, 1, 2))
    cv2.fillConvexPoly(hand_box, bound_hull.astype(np.int32), 1)
    margin = max(6, int(0.05 * float(np.linalg.norm(points[12] - points[0]))))
    hand_box = cv2.dilate(
        hand_box,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * margin + 1, 2 * margin + 1)),
        iterations=1,
    )
    binary &= hand_box

    # Remove background-coloured regions that touch the image border. Landmark
    # neighbourhoods are protected: they are certainly hand tissue.
    protected = np.zeros((height, width), dtype=np.uint8)
    for point in points:
        cv2.circle(protected, tuple(point.astype(int)), max(4, margin // 2), 1, -1)
    foreground_before = binary.copy()
    binary = remove_border_background(binary, image_bgr)
    binary[protected.astype(bool) & (foreground_before > 0)] = 1

    # Gridded or patterned backgrounds can isolate background cells from the
    # frame border, so they survive border removal. Near-white, unsaturated
    # cells inside the hand hull are never hand tissue (nails sit inside the
    # protected landmark disks).
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    white_background = (hsv[:, :, 1] < 22) & (hsv[:, :, 2] > 110)
    binary[white_background & hand_box.astype(bool) & ~protected.astype(bool)] = 0

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("hand segmentation produced no foreground")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    result = (labels == largest).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    result = cv2.morphologyEx(result, cv2.MORPH_CLOSE, kernel)
    if forearm_ratio > 0:
        result = trim_forearm(
            result, image_bgr, points, max_px=forearm_ratio * hand_pixels
        )
    return result


def tissue_likeness(colour_bgr: np.ndarray) -> bool:
    """Whether a colour is in the saturated skin/burn hue family.

    Burned skin departs from healthy skin colour (red, brown, dark red), so a
    fixed distance from the wrist colour would cut a burned forearm at the
    injury. Accept the saturated red-orange hue family shared by skin, blood
    and burn tissue. Desaturated pale/dark tissue (blister, eschar) is bridged
    in :func:`measure_forearm` instead of accepted here, so that a grey/white
    background cannot extend the forearm.
    """
    pixel = np.uint8([[colour_bgr]])
    hue, saturation, _ = cv2.cvtColor(pixel, cv2.COLOR_BGR2HSV)[0, 0]
    return bool(saturation >= 40 and (hue <= 45 or hue >= 150))


def segment_forearm(image_bgr: np.ndarray) -> np.ndarray:
    """Segment a forearm-only photo without hand landmarks.

    GrabCut is seeded with the image border as background and a central region
    as probable foreground, then the largest object is kept and validated as an
    elongated, skin-toned limb. Raises ``ValueError`` when the photo does not
    contain a plausible forearm.
    """
    height, width = image_bgr.shape[:2]
    if min(height, width) < 32:
        raise ValueError("image is too small to contain a forearm")
    if float(image_bgr.std()) < 4.0:
        # Uniform images make GrabCut's colour models degenerate and very slow.
        raise ValueError("image has no limb to segment")

    # GrabCut is iterative; bound the working resolution for large photos.
    scale = min(1.0, 768.0 / max(height, width))
    small = (
        image_bgr
        if scale >= 1.0
        else cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    )
    h, w = small.shape[:2]

    mask = np.full((h, w), cv2.GC_PR_BGD, dtype=np.uint8)
    border = max(2, int(0.02 * min(h, w)))
    mask[:border, :] = cv2.GC_BGD
    mask[-border:, :] = cv2.GC_BGD
    mask[:, :border] = cv2.GC_BGD
    mask[:, -border:] = cv2.GC_BGD
    inset_x, inset_y = int(0.10 * w), int(0.10 * h)
    mask[inset_y : h - inset_y, inset_x : w - inset_x] = cv2.GC_PR_FGD
    cv2.ellipse(
        mask,
        (w // 2, h // 2),
        (max(4, w // 4), max(4, h // 4)),
        0,
        0,
        360,
        cv2.GC_FGD,
        -1,
    )

    background = np.zeros((1, 65), dtype=np.float64)
    foreground = np.zeros((1, 65), dtype=np.float64)
    cv2.setRNGSeed(0)
    cv2.grabCut(small, mask, None, background, foreground, 3, cv2.GC_INIT_WITH_MASK)
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    binary = remove_border_background(binary, small)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("no forearm silhouette found")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if int(stats[largest, cv2.CC_STAT_AREA]) < 0.02 * h * w:
        raise ValueError("no forearm silhouette found")
    result = (labels == largest).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    result = cv2.morphologyEx(result, cv2.MORPH_CLOSE, kernel)

    ys, xs = np.nonzero(result)
    rectangle = cv2.minAreaRect(np.column_stack((xs, ys)).astype(np.float32))
    side_a, side_b = rectangle[1]
    long_side = max(side_a, side_b)
    short_side = max(1.0, min(side_a, side_b))
    if long_side / short_side < 2.2:
        raise ValueError("region is not elongated like a forearm")
    colour = np.median(small[ys, xs], axis=0).astype(np.uint8)
    if not tissue_likeness(colour):
        raise ValueError("region is not skin-toned like a forearm")

    if scale < 1.0:
        result = cv2.resize(result, (width, height), interpolation=cv2.INTER_NEAREST)
    return result


def hand_tissue_seed(image_bgr: np.ndarray) -> np.ndarray:
    """Coarse skin/burn-tissue seed that needs no hand landmarks.

    YCrCb chrominance accepts light and dark skin alike; saturated red-orange
    adds burn tissue that has left the healthy-skin chroma range.
    """
    ycrcb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2YCrCb)
    luminance = ycrcb[:, :, 0].astype(float)
    cr = ycrcb[:, :, 1].astype(float)
    cb = ycrcb[:, :, 2].astype(float)
    # A chroma magnitude floor keeps neutral warm greys (desks, shadows) out
    # even when their Cr/Cb happen to fall inside the broad skin ranges.
    chroma = np.hypot(cr - 128.0, cb - 128.0)
    skin = (
        (cr >= 133) & (cr <= 180) & (cb >= 77) & (cb <= 130)
        & (luminance > 30) & (chroma >= 18.0)
    )
    hsv = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)
    hue = hsv[:, :, 0].astype(float)
    saturation = hsv[:, :, 1].astype(float)
    value = hsv[:, :, 2].astype(float)
    burn = ((hue <= 25) | (hue >= 165)) & (saturation >= 90) & (value > 40)
    return skin | burn


def fill_enclosed_holes(mask: np.ndarray) -> np.ndarray:
    """Fill background holes fully enclosed by the subject (blisters, shading)."""
    inverse = (mask == 0).astype(np.uint8)
    count, labels = cv2.connectedComponents(inverse, 4)
    if count <= 1:
        return mask
    border = np.unique(
        np.concatenate((labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1]))
    )
    filled = mask.copy()
    for index in range(1, count):
        if index not in border:
            filled[labels == index] = 1
    return filled


def _segment_hand_grabcut(
    image_bgr: np.ndarray, *, allow_frame_filling: bool = False
) -> np.ndarray:
    """Segment a hand photo without landmarks using a skin-coloured seed.

    GrabCut is seeded from skin/burn-tissue colour instead of landmarks.
    Close-up skin photos (most of the frame, or three or more frame edges) are
    rejected: they have no usable outline to inflate. Body segments (trunk,
    thigh, ...) legitimately fill the frame and touch its edges, so callers
    reconstructing those pass ``allow_frame_filling=True`` to skip the
    hand-specific close-up rejection.
    """
    height, width = image_bgr.shape[:2]
    if min(height, width) < 32:
        raise ValueError("image is too small to contain a hand")
    if float(image_bgr.std()) < 4.0:
        raise ValueError("image has no hand to segment")

    scale = min(1.0, 768.0 / max(height, width))
    small = (
        image_bgr
        if scale >= 1.0
        else cv2.resize(image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    )
    h, w = small.shape[:2]
    seed = hand_tissue_seed(small)
    if seed.sum() < max(64, int(0.002 * h * w)):
        raise ValueError("no skin-toned hand region found")

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    seed_u8 = cv2.dilate(seed.astype(np.uint8), kernel, iterations=1)
    core = cv2.erode(seed_u8, kernel, iterations=1).astype(bool)

    mask = np.full((h, w), cv2.GC_PR_BGD, dtype=np.uint8)
    border = max(2, int(0.02 * min(h, w)))
    mask[:border, :] = cv2.GC_BGD
    mask[-border:, :] = cv2.GC_BGD
    mask[:, :border] = cv2.GC_BGD
    mask[:, -border:] = cv2.GC_BGD
    mask[seed_u8.astype(bool)] = cv2.GC_PR_FGD
    mask[core] = cv2.GC_FGD
    if allow_frame_filling:
        # Skin reaching every frame edge overwrites the sure-background
        # border above, leaving GrabCut without background samples (it
        # asserts). Re-assert the border; the silhouette loses only that
        # frame margin, which the inflated mesh never observed anyway.
        mask[:border, :] = cv2.GC_BGD
        mask[-border:, :] = cv2.GC_BGD
        mask[:, :border] = cv2.GC_BGD
        mask[:, -border:] = cv2.GC_BGD

    background = np.zeros((1, 65), dtype=np.float64)
    foreground = np.zeros((1, 65), dtype=np.float64)
    cv2.setRNGSeed(0)
    try:
        cv2.grabCut(small, mask, None, background, foreground, 3, cv2.GC_INIT_WITH_MASK)
    except cv2.error as exc:
        raise ValueError(f"skin segmentation failed: {exc}") from exc
    binary = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, 8)
    if count <= 1:
        raise ValueError("no hand silhouette found")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if int(stats[largest, cv2.CC_STAT_AREA]) < 0.01 * h * w:
        raise ValueError("no hand silhouette found")
    result = (labels == largest).astype(np.uint8)
    result = cv2.morphologyEx(result, cv2.MORPH_CLOSE, kernel)
    result = fill_enclosed_holes(result)

    area = int(result.sum())
    if not allow_frame_filling and area > 0.70 * h * w:
        raise ValueError("image is a close-up, not a whole hand")
    touches = (
        bool(result[0, :].any()),
        bool(result[-1, :].any()),
        bool(result[:, 0].any()),
        bool(result[:, -1].any()),
    )
    if not allow_frame_filling and sum(touches) >= 3:
        raise ValueError("image is a close-up, not a whole hand")

    ys, xs = np.nonzero(result)
    colour = np.median(small[ys, xs], axis=0).astype(np.uint8)
    if not tissue_likeness(colour):
        raise ValueError("region is not skin-toned like a hand")

    if scale < 1.0:
        result = cv2.resize(result, (width, height), interpolation=cv2.INTER_NEAREST)
    return result


def segment_hand_silhouette(
    image_bgr: np.ndarray, *, allow_frame_filling: bool = False
) -> np.ndarray:
    """Segment a hand photo without landmarks, including side-on poses.

    A hand seen edge-on may not be detected by the landmark model, yet its
    outline still carries curvature. The skin-seeded GrabCut outline is tried
    first; when it cannot isolate a usable outline (for example a close-up that
    fills the frame) and the SAM runtime is installed, SAM proposes the mask
    instead. Both are AI/colour heuristics, never a detected hand.

    ``allow_frame_filling`` is for body-segment reconstruction (trunk, thigh,
    ...), whose subject legitimately fills the frame; it disables the
    hand close-up rejection in the GrabCut attempt.
    """
    try:
        return _segment_hand_grabcut(
            image_bgr, allow_frame_filling=allow_frame_filling
        )
    except ValueError:
        from app.convert.ai_segment import sam_available, segment_with_sam

        if not sam_available():
            raise
        return segment_with_sam(image_bgr)


def measure_forearm(
    mask: np.ndarray, image_bgr: np.ndarray, points: np.ndarray
) -> float:
    """Measure supported forearm length in pixels along the wrist axis."""
    wrist, direction, perpendicular, half_width = forearm_frame(points)
    hand_pixels = float(np.linalg.norm(points[12] - points[0]))
    ys, xs = np.nonzero(mask)
    if len(xs) < 50:
        return 0.0
    offsets = np.column_stack((xs - wrist[0], ys - wrist[1])).astype(float)
    along = offsets @ direction
    across = np.abs(offsets @ perpendicular)
    band = (along >= 0) & (across <= half_width * 1.5)
    if band.sum() < 50:
        return 0.0

    step = max(2.0, 0.01 * hand_pixels)
    limit = float(along[band].max())
    bins = np.arange(0.0, limit + step, step)
    if len(bins) < 4:
        return 0.0
    wrist_pixels = band & (along < 3 * step)
    wrist_colour = (
        np.median(image_bgr[ys[wrist_pixels], xs[wrist_pixels]], axis=0)
        if wrist_pixels.any()
        else np.median(image_bgr[ys[band], xs[band]], axis=0)
    ).astype(float)
    minimum_width = max(6.0, 0.5 * half_width)

    count = len(bins) - 1
    widths = np.zeros(count)
    colours = np.zeros((count, 3))
    for index in range(count):
        selected = band & (along >= bins[index]) & (along < bins[index + 1])
        if selected.sum() < 3:
            widths[index] = 0.0
            colours[index] = wrist_colour
        else:
            widths[index] = 2.0 * float(np.percentile(across[selected], 95))
            colours[index] = np.median(image_bgr[ys[selected], xs[selected]], axis=0)

    # Direct support: same limb width, and colour close to the wrist or in
    # the skin/burn hue family.
    strong = np.zeros(count, dtype=bool)
    for index in range(count):
        if widths[index] < minimum_width:
            continue
        colour = colours[index]
        colour_distance = float(np.linalg.norm(colour - wrist_colour))
        if colour_distance <= 55 or tissue_likeness(colour.astype(np.uint8)):
            strong[index] = True

    # A pale blister or a charred patch inside a burn is a short gap in colour,
    # not the end of the forearm: bridge up to three bins between supports.
    supported = strong.copy()
    bridge = 3
    for index in range(count):
        if strong[index] or widths[index] < minimum_width:
            continue
        ahead = strong[index + 1 : index + 1 + bridge]
        if ahead.any() and (widths[index : index + 1 + len(ahead)] >= minimum_width).all():
            supported[index] = True

    weak_run = 0
    measured = 0.0
    for index in range(count):
        if not supported[index]:
            weak_run += 1
        else:
            weak_run = 0
            measured = float(bins[index + 1])
        if weak_run >= 3:
            break
    return measured


def trim_forearm(
    mask: np.ndarray,
    image_bgr: np.ndarray,
    points: np.ndarray,
    *,
    max_px: float | None = None,
) -> np.ndarray:
    """Cut the mask where the forearm stops being supported by skin colour.

    ``max_px`` is an optional cap on the kept length; it never extends the
    forearm beyond what the photo supports.
    """
    measured = measure_forearm(mask, image_bgr, points)
    if max_px is not None and max_px > 0:
        measured = min(measured, float(max_px))
    wrist, direction, perpendicular, half_width = forearm_frame(points)
    ys, xs = np.nonzero(mask)
    offsets = np.column_stack((xs - wrist[0], ys - wrist[1])).astype(float)
    along = offsets @ direction
    across = np.abs(offsets @ perpendicular)
    margin = max(3.0, 0.02 * float(np.linalg.norm(points[12] - points[0])))
    remove = (along > measured + margin) & (across < half_width * 1.6)
    if remove.any():
        mask[ys[remove], xs[remove]] = 0
    return mask


def project_to_field(
    mesh: trimesh.Trimesh,
    signed: np.ndarray,
    thickness: np.ndarray,
    z_limit: float,
    pad: int,
    *,
    rounds: int = 3,
) -> trimesh.Trimesh:
    """Snap vertices onto the implicit surface ``min(signed, thickness - |z|) = 0``.

    Subdivision adds vertices between voxels; projecting them onto the true
    zero level set recovers detail finer than the marching-cubes grid. The
    field has a crease where the silhouette term meets the thickness term, so
    each vertex is projected on its dominant term only: moving along the full
    3D gradient could jump between the two sheets and fold triangles.
    """
    height, width = signed.shape
    coords = np.column_stack(
        (mesh.vertices[:, 0] + pad, mesh.vertices[:, 1] + pad, mesh.vertices[:, 2])
    )

    def surface_at(values: np.ndarray) -> np.ndarray:
        row = np.clip(values[:, 1], 0, height - 1)
        column = np.clip(values[:, 0], 0, width - 1)
        return map_coordinates(signed, [row, column], order=1, mode="nearest")

    epsilon = 0.5
    for _ in range(rounds):
        depth = map_coordinates(
            thickness,
            [np.clip(coords[:, 1], 0, height - 1), np.clip(coords[:, 0], 0, width - 1)],
            order=1,
            mode="nearest",
        )
        surface = surface_at(coords)
        z = np.clip(coords[:, 2], -z_limit * 0.999, z_limit * 0.999)
        on_depth = (depth - np.abs(z)) <= surface
        coords[on_depth, 2] = np.sign(z[on_depth]) * depth[on_depth]

        silhouette = ~on_depth
        if silhouette.any():
            subset = coords[silhouette]
            gradient = np.zeros((len(subset), 2))
            for axis in range(2):
                shift = np.zeros(2)
                shift[axis] = epsilon
                plus = subset.copy()
                minus = subset.copy()
                plus[:, axis] += epsilon
                minus[:, axis] -= epsilon
                gradient[:, axis] = (
                    surface_at(plus) - surface_at(minus)
                ) / (2 * epsilon)
            denominator = np.maximum((gradient**2).sum(axis=1), 1e-9)
            coords[silhouette, :2] -= (
                surface[silhouette] / denominator
            )[:, None] * gradient
        coords[:, 2] = np.clip(coords[:, 2], -z_limit * 0.999, z_limit * 0.999)
    mesh.vertices = np.column_stack(
        (coords[:, 0] - pad, coords[:, 1] - pad, coords[:, 2])
    )
    return mesh


def inflate_hand(
    mask: np.ndarray | None,
    half_thickness: float,
    z_scale: float,
    *,
    signed: np.ndarray | None = None,
    refine: int = 0,
) -> trimesh.Trimesh:
    """Build a smooth closed surface from an outline and a thickness field.

    The implicit field is ``F(x, y, z) = t(x, y) - |z|`` where ``t`` grows with
    the distance to the outline. Marching cubes at ``F = 0`` yields rounded
    fingers, a full palm and a closed shell.

    ``signed`` lets the caller pass a sub-pixel distance field computed on the
    full-resolution outline instead of the down-scaled binary mask. ``refine``
    subdivides the result and projects the new vertices back onto the implicit
    surface, recovering detail finer than the voxel grid.
    """
    if signed is None:
        if mask is None:
            raise ValueError("an outline mask or a signed distance field is required")
        inside = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
        outside = cv2.distanceTransform(1 - mask, cv2.DIST_L2, 5)
        signed = inside - outside
    thickness = half_thickness * np.tanh(
        np.maximum(signed, 0.0) / max(half_thickness, 1e-3)
    )

    # Pad in every direction so the closed surface never touches the volume
    # boundary; marching cubes would otherwise leave it open at the outline.
    pad = 3
    signed = np.pad(signed, pad, mode="constant", constant_values=-pad)
    thickness = np.pad(thickness, pad, mode="constant", constant_values=0.0)
    z_limit = half_thickness * 1.12
    slices = int(np.clip(round(2 * z_limit * z_scale) + 3, 17, 161))
    z_values = np.linspace(-z_limit, z_limit, slices)
    dz = float(z_values[1] - z_values[0])
    # Intersect the inflated body with the silhouette: the signed distance term
    # closes the shell at the outline even where fingers are thinner than a voxel.
    field = np.minimum(
        signed[:, :, None],
        thickness[:, :, None] - np.abs(z_values)[None, None, :],
    )

    if field.max() <= 0:
        raise ValueError("hand thickness field is empty")
    vertices, faces, _, _ = marching_cubes(field, level=0.0, spacing=(1.0, 1.0, dz))
    # marching_cubes indexes the volume as (row, column, depth) = (y, x, z).
    points = np.column_stack(
        (
            vertices[:, 1] - pad,
            vertices[:, 0] - pad,
            # marching_cubes returns index-space coordinates: slice 0 is the
            # first z value, which we generated at -z_limit. Re-centre so the
            # surface straddles z = 0 and the underside is actually negative.
            vertices[:, 2] - z_limit,
        )
    )
    mesh = trimesh.Trimesh(vertices=points, faces=faces, process=True)
    mesh.fix_normals()
    if refine > 0:
        refined = mesh.copy()
        for _ in range(refine):
            refined = refined.subdivide()
            # Taubin smoothing removes the marching-cubes staircase without the
            # volume loss of plain Laplacian smoothing; projection restores the
            # exact implicit surface afterwards.
            trimesh.smoothing.filter_taubin(
                refined, lamb=0.5, nu=-0.53, iterations=6
            )
            project_to_field(refined, signed, thickness, z_limit, pad)
        # Refinement is cosmetic: never let it downgrade a valid surface.
        refined.update_faces(refined.nondegenerate_faces())
        refined.merge_vertices()
        refined.remove_unreferenced_vertices()
        if not refined.is_watertight:
            refined.fill_holes()
        if refined.is_watertight:
            mesh = refined
    if not mesh.is_watertight:
        mesh.fill_holes()
    if not mesh.is_watertight or len(mesh.faces) < 100:
        raise ValueError("volumetric hand surface was not watertight")
    return mesh


def build_silhouette_mesh(
    image_bgr: np.ndarray,
    screen_landmarks: list[object],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
    mask: np.ndarray | None = None,
) -> tuple[trimesh.Trimesh, dict, np.ndarray]:
    """Build a smooth volumetric hand surface matched to the photo outline."""
    height, width = image_bgr.shape[:2]
    points = landmark_pixels(screen_landmarks, width, height)
    hand_pixels = float(np.linalg.norm(points[12] - points[0]))
    if hand_pixels <= 1e-3:
        raise ValueError("degenerate hand landmarks")
    settings = DETAIL_RESOLUTION.get(detail, DETAIL_RESOLUTION["balanced"])
    if mask is None:
        mask = segment_hand(
            image_bgr,
            screen_landmarks,
            forearm_ratio=max(forearm_mm, 0.0) / max(target_length_mm, 1e-6),
        )

    ys, xs = np.nonzero(mask)
    if len(xs) < 100:
        raise ValueError("hand silhouette is too small")
    pad = 6
    x0, x1 = max(0, xs.min() - pad), min(width, xs.max() + pad + 1)
    y0, y1 = max(0, ys.min() - pad), min(height, ys.max() + pad + 1)
    crop = mask[y0:y1, x0:x1]

    resolution = float(settings["long_side"])
    # Use the whole frame when the hand is the subject; keep hand detail when a
    # long forearm shares the frame.
    scale_xy = min(
        1.0,
        max(
            resolution / max(crop.shape),
            (0.62 * resolution) / max(hand_pixels, 1e-6),
        ),
    )
    target_w = max(8, int(round(crop.shape[1] * scale_xy)))
    target_h = max(8, int(round(crop.shape[0] * scale_xy)))

    # Resample the signed distance field, not the binary mask: the outline keeps
    # sub-pixel accuracy instead of nearest-neighbour stair steps.
    inside = cv2.distanceTransform(crop, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1 - crop, cv2.DIST_L2, 5)
    signed = cv2.resize(
        inside - outside, (target_w, target_h), interpolation=cv2.INTER_AREA
    )

    # Anatomical depth cap: a hand is about 0.15 of its length thick at most.
    half_thickness = 0.075 * hand_pixels * scale_xy
    refine = 1 if detail == "ultra" else 0
    mesh = inflate_hand(
        None,
        half_thickness,
        float(settings["z_scale"]),
        signed=signed,
        refine=refine,
    )

    # Back to original image pixels for UVs and for the millimetre transform.
    mesh.vertices[:, 0] = mesh.vertices[:, 0] / scale_xy + x0
    mesh.vertices[:, 1] = mesh.vertices[:, 1] / scale_xy + y0
    mesh.vertices[:, 2] = mesh.vertices[:, 2] / scale_xy

    uv = np.column_stack(
        (mesh.vertices[:, 0] / width, 1.0 - mesh.vertices[:, 1] / height)
    )

    translate = np.eye(4)
    translate[0, 3] = -points[0, 0]
    translate[1, 3] = -points[0, 1]
    translate[2, 3] = 0.0
    scale_mm = target_length_mm / hand_pixels
    scale_matrix = np.diag((scale_mm, -scale_mm, scale_mm, 1.0))
    mesh.apply_transform(scale_matrix @ translate)
    mesh.fix_normals()

    forearm_px = measure_forearm(mask, image_bgr, points)
    forearm_visible_mm = forearm_px * target_length_mm / max(hand_pixels, 1e-6)
    cap_px = (
        forearm_mm / max(target_length_mm, 1e-6) * hand_pixels if forearm_mm > 0 else 0.0
    )
    capped = bool(cap_px > 0 and forearm_px >= cap_px - 1.0)
    if forearm_mm > 0:
        forearm_visible_mm = min(forearm_visible_mm, forearm_mm)
    meta = {
        "engine": "photo-volume",
        "detail": detail if detail in DETAIL_RESOLUTION else "balanced",
        "landmarks": len(points),
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "target_length_mm": target_length_mm,
        "forearm_mm": round(forearm_visible_mm, 1),
        "forearm_max_mm": forearm_mm,
        "forearm_capped": capped,
        "forearm_source": "photo" if forearm_visible_mm >= 10.0 else "not_visible",
        "silhouette_area_px": int(crop.sum()),
        "volume_resolution": [target_w, target_h],
        "surface_refine": refine,
        # z is divided back by scale_xy before the millimetre transform.
        "thickness_mm": round(
            float(2 * half_thickness / max(scale_xy, 1e-6) * scale_mm), 2
        ),
    }
    return mesh, meta, uv


def build_forearm_mesh(
    image_bgr: np.ndarray,
    mask: np.ndarray,
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    depth_cap_fraction: float | None = None,
) -> tuple[trimesh.Trimesh, dict, np.ndarray]:
    """Build a smooth volumetric forearm surface from its photo silhouette.

    With no hand landmarks there is no anatomical scale reference, so the
    visible forearm's long axis is scaled to ``target_length_mm``. That scale
    is reported as assumed, never as measured.

    ``depth_cap_fraction`` limits the half-thickness to that fraction of the
    long axis. Hand-shaped subjects pass 0.075 (a hand is ~15% of its length
    thick in total); a long, narrow forearm needs no cap.
    """
    height, width = image_bgr.shape[:2]
    settings = DETAIL_RESOLUTION.get(detail, DETAIL_RESOLUTION["balanced"])
    ys, xs = np.nonzero(mask)
    if len(xs) < 200:
        raise ValueError("forearm silhouette is too small")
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
    if length_px < 40:
        raise ValueError("forearm silhouette is too short")
    scale_mm = target_length_mm / length_px

    resolution = float(settings["long_side"])
    base_scale = min(1.0, resolution / max(crop.shape))
    inside = cv2.distanceTransform(crop, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1 - crop, cv2.DIST_L2, 5)
    distance_field = inside - outside

    # Limb depth is inferred from the apparent width; the hidden side is
    # estimated, never observed.
    average_width_px = float(crop.sum()) / max(length_px, 1e-6)
    half_thickness_px = 0.55 * average_width_px
    if depth_cap_fraction is not None:
        # A hand is at most ~15% of its length thick in total; without this
        # cap a broad hand silhouette inflates into a balloon.
        half_thickness_px = min(half_thickness_px, depth_cap_fraction * length_px)
    refine = 1 if detail == "ultra" else 0
    mesh = None
    scale_xy = base_scale
    # Marching cubes can leave an open surface at one resolution while closing
    # at a nearby one, so retry at other scales before failing the photo.
    for factor in (1.0, 0.75, 0.5, 1.5, 2.0):
        scale_xy = min(1.0, factor * base_scale)
        target_w = max(8, int(round(crop.shape[1] * scale_xy)))
        target_h = max(8, int(round(crop.shape[0] * scale_xy)))
        signed = cv2.resize(
            distance_field, (target_w, target_h), interpolation=cv2.INTER_AREA
        )
        half_thickness = half_thickness_px * scale_xy
        try:
            mesh = inflate_hand(
                None,
                half_thickness,
                float(settings["z_scale"]),
                signed=signed,
                refine=refine,
            )
        except ValueError:
            continue
        break
    if mesh is None:
        raise ValueError("volumetric hand surface was not watertight")

    mesh.vertices[:, 0] = mesh.vertices[:, 0] / scale_xy + x0
    mesh.vertices[:, 1] = mesh.vertices[:, 1] / scale_xy + y0
    mesh.vertices[:, 2] = mesh.vertices[:, 2] / scale_xy

    uv = np.column_stack(
        (mesh.vertices[:, 0] / width, 1.0 - mesh.vertices[:, 1] / height)
    )

    translate = np.eye(4)
    translate[0, 3] = -centre[0]
    translate[1, 3] = -centre[1]
    scale_matrix = np.diag((scale_mm, -scale_mm, scale_mm, 1.0))
    mesh.apply_transform(scale_matrix @ translate)
    mesh.fix_normals()

    meta = {
        "engine": "photo-volume",
        "subject": "forearm",
        "detail": detail if detail in DETAIL_RESOLUTION else "balanced",
        "landmarks": 0,
        "watertight": bool(mesh.is_watertight),
        "faces": int(len(mesh.faces)),
        "vertices": int(len(mesh.vertices)),
        "target_length_mm": target_length_mm,
        "scale_source": "target-length-assumed",
        "forearm_mm": round(length_px * scale_mm, 1),
        "forearm_source": "photo",
        "silhouette_area_px": int(crop.sum()),
        "volume_resolution": [target_w, target_h],
        "thickness_mm": round(float(2 * half_thickness_px * scale_mm), 2),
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
