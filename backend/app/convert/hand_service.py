"""MediaPipe-backed hand landmark extraction for the local worker."""

from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

import cv2
import numpy as np
import trimesh

from app.convert.hand_mesh import build_hand_mesh
from app.convert.hand_silhouette import (
    build_forearm_mesh,
    build_silhouette_mesh,
    classify_visible_side,
    segment_forearm,
    segment_hand,
    segment_hand_silhouette,
)
from app.convert.hand_texture import (
    HAND_TBSA_REFERENCE_PERCENT,
    colourise_hand,
    landmark_roi,
    primary_uv_bbox,
)

MODEL_URL = (
    "https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/"
    "resolve/main/hand_landmarker.task"
)
MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "hand_landmarker.task"


def ensure_model() -> Path:
    """Download the MediaPipe hand model once, with no credentials or paid API."""
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1000:
        return MODEL_PATH
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MODEL_PATH.with_suffix(".download")
    try:
        urllib.request.urlretrieve(MODEL_URL, temporary)
        shutil.move(str(temporary), str(MODEL_PATH))
    except Exception as exc:  # noqa: BLE001 - network errors vary by platform
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"could not download the hand landmark model: {exc}") from exc
    return MODEL_PATH


def detect_hands(image: np.ndarray) -> list[dict]:
    """Return one entry per detected hand with 21 world landmarks."""
    try:
        import mediapipe as mp
    except (ImportError, OSError) as exc:
        raise RuntimeError(
            "MediaPipe is unavailable. Install mediapipe and ensure libEGL is in LD_LIBRARY_PATH."
        ) from exc

    model_path = ensure_model()
    BaseOptions = mp.tasks.BaseOptions
    HandLandmarker = mp.tasks.vision.HandLandmarker
    HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
    VisionRunningMode = mp.tasks.vision.RunningMode
    options = HandLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path)),
        running_mode=VisionRunningMode.IMAGE,
        num_hands=2,
    )
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    with HandLandmarker.create_from_options(options) as landmarker:
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))

    hands: list[dict] = []
    for index, world in enumerate(result.hand_world_landmarks):
        screen = result.hand_landmarks[index]
        xs = [point.x for point in screen]
        ys = [point.y for point in screen]
        bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        handedness = (
            result.handedness[index][0].category_name
            if result.handedness and result.handedness[index]
            else "Unknown"
        )
        handedness_score = (
            float(result.handedness[index][0].score)
            if result.handedness and result.handedness[index]
            else 0.0
        )
        hands.append({
            "world": list(world),
            "screen": list(screen),
            "bbox_area": bbox_area,
            "handedness": handedness,
            "score": handedness_score,
            "landmarks": len(world),
        })
    return sorted(hands, key=lambda item: item["bbox_area"], reverse=True)


def _as_bgr(image: np.ndarray) -> np.ndarray:
    """Normalise an uploaded image to three-channel BGR."""
    if image.ndim == 3 and image.shape[2] == 4:
        return image[:, :, :3]
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    return image


def reconstruct_forearm(
    images: list[np.ndarray],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Build a 3D forearm or hand silhouette when no hand is detected.

    Without hand landmarks there is no anatomical scale reference, so the
    visible subject is scaled to ``target_length_mm`` and the result reports
    that the scale is assumed. A side-on hand that the landmark model misses is
    still reconstructed from its outline, which carries the curvature.
    """
    last_reasons: list[str] = []
    for image_index, image in enumerate(images):
        source = _as_bgr(image)
        reasons: list[str] = []
        for subject, segment in (
            ("forearm", segment_forearm),
            ("hand", segment_hand_silhouette),
        ):
            try:
                mask = segment(source)
                mesh, meta, vertex_uv = build_forearm_mesh(
                    source,
                    mask,
                    detail=detail,
                    target_length_mm=target_length_mm,
                    depth_cap_fraction=0.075 if subject == "hand" else None,
                )
            except (ValueError, RuntimeError) as exc:
                reasons.append(f"{subject}: {exc}")
                continue
            source_rgb = cv2.cvtColor(source, cv2.COLOR_BGR2RGB)
            mesh, texture_meta = colourise_hand(
                mesh,
                image_rgb=source_rgb,
                target_length_mm=target_length_mm,
                vertex_uv=vertex_uv,
                source_mask=mask,
                roi_mask=mask,
                hand_reference_percent=(
                    HAND_TBSA_REFERENCE_PERCENT if subject == "hand" else None
                ),
            )
            subject_fields = (
                {
                    "forearm_max_mm": forearm_mm,
                    "forearm_cap_ignored": True,
                    "side_note": (
                        "Forearm-only input: no hand was detected. Only the photographed "
                        "surface is observed; the hidden surface is estimated."
                    ),
                }
                if subject == "forearm"
                else {
                    "subject": "hand",
                    "forearm_mm": 0.0,
                    "forearm_max_mm": forearm_mm,
                    "forearm_source": "not_visible",
                    "forearm_cap_ignored": True,
                    "side_note": (
                        "Silhouette-only hand: no landmarks were detected (side or "
                        "unusual pose). Scale is assumed from the target length; the "
                        "hidden surface is estimated."
                    ),
                }
            )
            meta.update({
                "handedness": "Unknown",
                "detections": 0,
                "input_images": len(images),
                "source_image": image_index,
                "geometry_fallback": None,
                "visible_side": "unknown",
                "side_confidence": "no-hand-landmarks",
                "opposite_side": "estimated",
                **subject_fields,
                "accuracy_percent": round(
                    100.0 * float(texture_meta.get("texture_coverage", 0.0)), 1
                ),
                "accuracy_basis": (
                    "texture coverage; heuristic, not a validated 3D accuracy metric"
                ),
                **texture_meta,
            })
            return mesh, meta
        last_reasons = reasons
    raise ValueError(
        "no hand or forearm found in the uploaded photos"
        + (f" ({'; '.join(last_reasons[:4])})" if last_reasons else "")
    )


def reconstruct_hand_panorama(
    image: np.ndarray,
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Pick the strongest hand view from a panorama and reconstruct it.

    A panorama is just a very wide photo; the hand may sit anywhere in it.
    Overlapping square-ish tiles are scanned for the strongest detection and
    only that tile is reconstructed, so the result is a normal photo-volume
    hand labelled with where it came from.
    """
    from app.convert.panorama import (
        equirectangular_views,
        is_equirectangular,
        panorama_tiles,
    )

    source = _as_bgr(image)
    if is_equirectangular(source):
        # A 360 panorama needs unwrapping, not slicing: extract perspective
        # views around the horizon and let the detector pick the hand.
        candidates: list[tuple[float, np.ndarray]] = list(equirectangular_views(source))
        mode = "equirectangular-views"
    else:
        candidates = [(float(offset), tile) for offset, tile in panorama_tiles(source)]
        mode = "wide-image-tiles"
    best: tuple[float, np.ndarray, float] | None = None
    for offset, tile in candidates:
        for hand in detect_hands(tile):
            score = float(hand.get("score", 0.0))
            if best is None or score > best[2]:
                best = (offset, tile, score)
    if best is None:
        raise ValueError("no hand detected in the panorama")
    mesh, meta = reconstruct_hand(
        [best[1]],
        detail=detail,
        target_length_mm=target_length_mm,
        forearm_mm=forearm_mm,
    )
    meta["source"] = "panorama"
    meta["panorama"] = {
        "mode": mode,
        "tiles_scanned": len(candidates),
        "tile_offset_px": int(best[0]) if mode == "wide-image-tiles" else 0,
        "view_yaw_deg": best[0] if mode == "equirectangular-views" else None,
        "tile_size_px": [int(best[1].shape[1]), int(best[1].shape[0])],
        "detection_score": round(best[2], 4),
    }
    return mesh, meta


def reconstruct_hand_ai(
    images: list[np.ndarray],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Build a textured hand from a SAM-proposed mask (the AI sub-section).

    The AI proposes the silhouette from a colour seed; the deterministic
    builder inflates it and the source photo stays the texture. Scale is
    assumed from the target length because no landmarks are used.
    """
    from app.convert.ai_segment import segment_with_sam

    for image_index, image in enumerate(images):
        source = _as_bgr(image)
        try:
            mask = segment_with_sam(source)
            mesh, meta, vertex_uv = build_forearm_mesh(
                source,
                mask,
                detail=detail,
                target_length_mm=target_length_mm,
                depth_cap_fraction=0.075,
            )
        except (ValueError, RuntimeError):
            continue
        source_rgb = cv2.cvtColor(source, cv2.COLOR_BGR2RGB)
        mesh, texture_meta = colourise_hand(
            mesh,
            image_rgb=source_rgb,
            target_length_mm=target_length_mm,
            vertex_uv=vertex_uv,
            source_mask=mask,
            roi_mask=mask,
            hand_reference_percent=HAND_TBSA_REFERENCE_PERCENT,
        )
        meta.update({
            "engine": "ai-sam-photo-volume",
            "subject": "hand",
            "handedness": "Unknown",
            "detections": 0,
            "input_images": len(images),
            "source_image": image_index,
            "forearm_mm": 0.0,
            "forearm_source": "not_visible",
            "forearm_cap_ignored": True,
            "geometry_fallback": None,
            "visible_side": "unknown",
            "side_confidence": "no-hand-landmarks",
            "opposite_side": "estimated",
            "side_note": (
                "AI segmentation (SAM) from a colour seed: no landmarks. Scale is "
                "assumed from the target length; the hidden surface is estimated."
            ),
            "accuracy_percent": round(
                100.0 * float(texture_meta.get("texture_coverage", 0.0)), 1
            ),
            "accuracy_basis": (
                "texture coverage; heuristic, not a validated 3D accuracy metric"
            ),
            "ai_segmentation": "segment-anything vit_b",
            **texture_meta,
            "analysis_mode": "ai",
        })
        return mesh, meta
    raise ValueError("AI segmentation found no hand in the uploaded photos")


def _exclude_detected_hands(
    mask: np.ndarray, source: np.ndarray
) -> tuple[np.ndarray, int]:
    """Remove detected-hand regions from a body-segment mask.

    A hand resting on the torso/arm is skin-connected to it, so silhouette
    segmentation merges them. When another segment is requested, cut the
    hand(s) out by their landmark hulls and keep the largest remainder.
    Returns ``(mask, hands_removed)``.
    """
    try:
        hands = detect_hands(source)
    except (ValueError, RuntimeError):
        return mask, 0
    if not hands:
        return mask, 0
    height, width = source.shape[:2]
    remaining = mask.copy()
    removed = 0
    for hand in hands[:2]:
        screen = hand.get("screen") or []
        if len(screen) != 21:
            continue
        hull = landmark_roi(screen, width, height)
        if np.any(remaining.astype(bool) & hull):
            remaining[hull] = 0
            removed += 1
    if removed == 0:
        return mask, 0
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        remaining.astype(np.uint8), 8
    )
    if count <= 1 or int(stats[1:, cv2.CC_STAT_AREA].max()) < 200:
        raise ValueError("only a hand is visible; no other body segment remains")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (labels == largest).astype(np.uint8), removed


def reconstruct_body_segment(
    images: list[np.ndarray],
    *,
    segment_id: str,
    age_band: str = "adult",
    detail: str = "balanced",
    target_length_mm: float = 180.0,
) -> tuple[trimesh.Trimesh, dict]:
    """Reconstruct any body segment from its photo silhouette.

    Segmentation is the skin-seeded silhouette (with SAM fallback); scale is
    assumed from the target length and depth from apparent width, both
    reported as assumed. TBSA uses the Lund--Browder surface percentage for
    the segment and age band. Detected hands overlapping the segment are
    excluded from the mask (they belong to the hand segment, not this one).
    """
    from app.convert.body_segments import surface_percent

    percent = surface_percent(segment_id, age_band)
    reasons: list[str] = []
    for image_index, image in enumerate(images):
        source = _as_bgr(image)
        hands_excluded = 0
        try:
            # A trunk/thigh legitimately fills the frame and touches its
            # edges; the hand close-up rejection must not fail those photos,
            # including photos where a hand overlaps the segment.
            mask = segment_hand_silhouette(source, allow_frame_filling=True)
            mask, hands_excluded = _exclude_detected_hands(mask, source)
            mesh, meta, vertex_uv = build_forearm_mesh(
                source, mask, detail=detail, target_length_mm=target_length_mm
            )
        except (ValueError, RuntimeError) as exc:
            reasons.append(str(exc))
            continue
        source_rgb = cv2.cvtColor(source, cv2.COLOR_BGR2RGB)
        mesh, texture_meta = colourise_hand(
            mesh,
            image_rgb=source_rgb,
            target_length_mm=target_length_mm,
            vertex_uv=vertex_uv,
            source_mask=mask,
            roi_mask=mask,
            segment_surface_percent=percent,
            segment_id=segment_id,
        )
        meta.update({
            "subject": segment_id,
            "body_segment": segment_id,
            "age_band": age_band,
            "segment_surface_percent": percent,
            "handedness": "Unknown",
            "detections": 0,
            "input_images": len(images),
            "source_image": image_index,
            "geometry_fallback": None,
            "visible_side": "unknown",
            "side_confidence": "silhouette-only",
            "opposite_side": "estimated",
            "hands_excluded": hands_excluded,
            "side_note": (
                f"Body-segment reconstruction ({segment_id}): silhouette only, "
                "scale assumed from the target length; hidden surface estimated."
                + (
                    f" {hands_excluded} overlapping hand(s) excluded from this "
                    "segment; the occluded area is not observed."
                    if hands_excluded
                    else ""
                )
            ),
            "forearm_mm": 0.0,
            "forearm_source": "not_visible",
            "accuracy_percent": round(
                100.0 * float(texture_meta.get("texture_coverage", 0.0)), 1
            ),
            "accuracy_basis": (
                "texture coverage; heuristic, not a validated 3D accuracy metric"
            ),
            **texture_meta,
        })
        return mesh, meta
    raise ValueError(
        "no body segment found in the uploaded photos"
        + (f" ({'; '.join(reasons[:3])})" if reasons else "")
    )


def reconstruct_hand(
    images: list[np.ndarray],
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 0.0,
    body_segment: str | None = None,
    age_band: str = "adult",
) -> tuple[trimesh.Trimesh, dict]:
    """Detect hands and build a silhouette mesh from the strongest detection.

    With ``body_segment`` set to a Lund--Browder surface segment, reconstruct
    that body part from its silhouette instead (whole-body support).
    """
    if body_segment:
        return reconstruct_body_segment(
            images,
            segment_id=body_segment,
            age_band=age_band,
            detail=detail,
            target_length_mm=target_length_mm,
        )
    candidates: list[dict] = []
    for image_index, image in enumerate(images):
        for hand in detect_hands(image):
            hand["image_index"] = image_index
            candidates.append(hand)
    if not candidates:
        return reconstruct_forearm(
            images,
            detail=detail,
            target_length_mm=target_length_mm,
            forearm_mm=forearm_mm,
        )
    best = candidates[0]
    if int(best["landmarks"]) != 21:
        raise ValueError("hand detection did not produce 21 landmarks")

    source = _as_bgr(images[best["image_index"]])
    source_rgb = cv2.cvtColor(source, cv2.COLOR_BGR2RGB)

    vertex_uv = None
    hand_mask = None
    try:
        hand_mask = segment_hand(
            source,
            best["screen"],
            forearm_ratio=max(forearm_mm, 0.0) / max(target_length_mm, 1e-6),
        )
        mesh, meta, vertex_uv = build_silhouette_mesh(
            source,
            best["screen"],
            detail=detail,
            target_length_mm=target_length_mm,
            forearm_mm=forearm_mm,
            mask=hand_mask,
        )
        meta["geometry_fallback"] = None
    except (ValueError, RuntimeError) as exc:
        # Retry without the forearm before giving up on the photo silhouette:
        # a hand-only photo surface is far better than an invented limb.
        try:
            hand_mask = segment_hand(source, best["screen"], forearm_ratio=0.0)
            mesh, meta, vertex_uv = build_silhouette_mesh(
                source,
                best["screen"],
                detail=detail,
                target_length_mm=target_length_mm,
                forearm_mm=0.0,
                mask=hand_mask,
            )
            meta["geometry_fallback"] = (
                f"forearm pass failed ({exc}); rebuilt the hand without it"
            )
            meta["forearm_max_mm"] = forearm_mm
            meta["forearm_source"] = "not_visible"
            meta["forearm_mm"] = 0.0
        except (ValueError, RuntimeError) as retry_exc:
            # Last resort: landmark-driven hand, still without a synthetic limb.
            mesh, meta = build_hand_mesh(
                best["world"],
                detail=detail,
                target_length_mm=target_length_mm,
                forearm_mm=0.0,
            )
            meta["geometry_fallback"] = str(retry_exc)
            meta["forearm_max_mm"] = forearm_mm
            meta["forearm_source"] = "not_visible"
            meta["forearm_mm"] = 0.0

    height, width = source_rgb.shape[:2]
    secondary = next(
        (
            candidate
            for candidate in candidates[1:]
            if candidate["image_index"] == best["image_index"]
        ),
        None,
    )
    secondary_bbox = (
        primary_uv_bbox(secondary["screen"], width, height)
        if secondary and vertex_uv is not None
        else None
    )

    mesh, texture_meta = colourise_hand(
        mesh,
        image_rgb=source_rgb,
        world_landmarks=best["world"],
        screen_landmarks=best["screen"],
        target_length_mm=target_length_mm,
        vertex_uv=vertex_uv,
        secondary_uv_bbox=secondary_bbox,
        source_mask=hand_mask,
        hand_reference_percent=HAND_TBSA_REFERENCE_PERCENT,
    )
    # One headline number: how much of the surface is textured from the photo,
    # weighted by how confident the hand detector was. The formula is explicit
    # and is not a validated 3D accuracy metric.
    detection_score = float(best.get("score", 0.0))
    coverage = float(texture_meta.get("texture_coverage", 0.0))
    accuracy_percent = round(
        100.0 * coverage * (detection_score if detection_score > 0 else 1.0), 1
    )
    side = classify_visible_side(source_rgb, best["screen"])
    if secondary_bbox is not None:
        # Two views of one hand in a single frame: each surface is textured
        # from its own view. Which view is palm vs dorsum is inferred.
        side.update({
            "visible_side": "both",
            "side_pair": "front+back",
            "side_confidence": "paired-views-inferred",
            "opposite_side": "textured-from-second-view",
        })
    meta.update({
        "subject": "hand",
        "handedness": best["handedness"],
        "hand_detection_score": round(float(best.get("score", 0.0)), 4),
        "accuracy_percent": accuracy_percent,
        "accuracy_basis": (
            "texture coverage × hand-detection confidence; "
            "heuristic, not a validated 3D accuracy metric"
        ),
        "detections": len(candidates),
        "input_images": len(images),
        "source_image": best["image_index"],
        **side,
        "side_note": (
            "Both photographed sides are textured from paired views; front/back "
            "assignment is inferred."
            if secondary_bbox is not None
            else "Only the photographed side is observed; the opposite side is estimated."
        ),
        **texture_meta,
    })
    return mesh, meta
