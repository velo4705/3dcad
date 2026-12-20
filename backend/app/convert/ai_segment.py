"""AI-driven hand segmentation with Segment Anything (SAM).

This is the optional AI sub-section, separate from the deterministic path:
SAM proposes the hand mask from a colour seed (no landmarks), and the existing
volumetric builder turns that mask into a textured mesh. The 375 MB ViT-B
checkpoint is downloaded on first use and never committed.
"""

from __future__ import annotations

import gc
import os
import threading
import urllib.request
from pathlib import Path

import cv2
import numpy as np

MODEL_URL = "https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth"
MODEL_PATH = Path(__file__).resolve().parents[2] / "models" / "sam_vit_b_01ec64.pth"
# Seconds of idle time before the cached model is released. The checkpoint
# stays on disk, so a later call only pays the load time again.
IDLE_RELEASE_SECONDS = float(os.environ.get("SAM_IDLE_RELEASE_SECONDS", "120"))

_lock = threading.Lock()
_predictor: object | None = None
_idle_timer: threading.Timer | None = None


def release_sam() -> None:
    """Drop the cached predictor so torch's memory can be reclaimed."""
    global _predictor, _idle_timer
    with _lock:
        _predictor = None
        _idle_timer = None
    gc.collect()


def schedule_sam_release() -> None:
    """Release the model after an idle period, cancelling earlier timers."""
    global _idle_timer
    with _lock:
        if _idle_timer is not None:
            _idle_timer.cancel()
        timer = threading.Timer(max(1.0, IDLE_RELEASE_SECONDS), release_sam)
        timer.daemon = True
        timer.start()
        _idle_timer = timer


def sam_available() -> bool:
    """Whether the SAM runtime (torch + package) is installed."""
    try:
        import segment_anything  # noqa: F401
        import torch  # noqa: F401
    except (ImportError, OSError):
        return False
    return True


def ensure_sam_model() -> Path:
    """Download the SAM checkpoint once, with no credentials or paid API."""
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000:
        return MODEL_PATH
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MODEL_PATH.with_suffix(".download")
    try:
        urllib.request.urlretrieve(MODEL_URL, temporary)
        temporary.replace(MODEL_PATH)
    except Exception as exc:  # noqa: BLE001 - network errors vary by platform
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"could not download the SAM model: {exc}") from exc
    return MODEL_PATH


def _get_predictor() -> object:
    global _predictor
    if _predictor is not None:
        return _predictor
    with _lock:
        if _predictor is not None:
            return _predictor
        try:
            import torch
            from segment_anything import SamPredictor, sam_model_registry
        except (ImportError, OSError) as exc:
            raise RuntimeError(
                "SAM is unavailable. Install CPU torch and segment-anything-py "
                "in the worker environment."
            ) from exc
        torch.set_num_threads(max(1, min(8, torch.get_num_threads())))
        sam = sam_model_registry["vit_b"](checkpoint=str(ensure_sam_model()))
        sam.eval()
        _predictor = SamPredictor(sam)
        return _predictor


def sam_prompt(
    image_bgr: np.ndarray, seed: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Box and labelled points for SAM, derived from a colour seed only."""
    height, width = image_bgr.shape[:2]
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    seed_u8 = cv2.morphologyEx(seed.astype(np.uint8), cv2.MORPH_OPEN, kernel)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(seed_u8, 8)
    if count <= 1:
        raise ValueError("no hand-like colour seed for AI segmentation")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    component = labels == largest
    if int(component.sum()) < 64:
        raise ValueError("no hand-like colour seed for AI segmentation")

    ys, xs = np.nonzero(component)
    box = np.array([xs.min(), ys.min(), xs.max(), ys.max()], dtype=float)
    pad_x, pad_y = 0.05 * (box[2] - box[0]), 0.05 * (box[3] - box[1])
    box = np.array(
        [
            max(0.0, box[0] - pad_x),
            max(0.0, box[1] - pad_y),
            min(width - 1.0, box[2] + pad_x),
            min(height - 1.0, box[3] + pad_y),
        ]
    )
    indices = np.linspace(0, len(xs) - 1, 5).astype(int)
    positive = np.column_stack((xs[indices], ys[indices])).astype(float)
    negative = np.array(
        [[5, 5], [width - 6, 5], [5, height - 6], [width - 6, height - 6]],
        dtype=float,
    )
    points = np.vstack((positive, negative))
    point_labels = np.array([1] * len(positive) + [0] * len(negative))
    return box, points, point_labels


def refine_sam_mask(mask: np.ndarray, image_bgr: np.ndarray) -> np.ndarray:
    """Clean a raw SAM mask into a usable hand silhouette.

    Close speckle, drop border-connected background, refill enclosed holes
    (blisters, shading) and keep the largest component. The mask is otherwise
    left as the AI proposed it: constraining it to the colour seed was measured
    to cut real hand pixels and lower agreement with the manual mask.
    """
    from app.convert.hand_silhouette import (
        fill_enclosed_holes,
        remove_border_background,
    )

    refined = cv2.morphologyEx(
        mask.astype(np.uint8),
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
    )
    # SAM can include the scene around the hand; drop background-coloured
    # regions connected to the frame border, exactly like the manual path.
    refined = remove_border_background(refined, image_bgr)
    refined = fill_enclosed_holes(refined)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(refined, 8)
    if count <= 1:
        raise ValueError("SAM returned an empty hand mask")
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    if int(stats[largest, cv2.CC_STAT_AREA]) < 0.01 * refined.size:
        raise ValueError("SAM hand mask is too small")
    return (labels == largest).astype(np.uint8)


def segment_with_sam(image_bgr: np.ndarray) -> np.ndarray:
    """Return a 0/1 uint8 hand mask proposed by SAM from a colour seed."""
    from app.convert.hand_silhouette import hand_tissue_seed

    seed = hand_tissue_seed(image_bgr)
    box, points, point_labels = sam_prompt(image_bgr, seed)
    predictor = _get_predictor()
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
    predictor.set_image(rgb)  # type: ignore[attr-defined]
    masks, scores, _ = predictor.predict(  # type: ignore[attr-defined]
        point_coords=points,
        point_labels=point_labels,
        box=box,
        multimask_output=True,
    )
    plausible = [
        index
        for index in range(len(masks))
        if 0.005 < float(masks[index].mean()) < 0.8
    ]
    if not plausible:
        raise ValueError("SAM returned no plausible hand mask")
    best = max(plausible, key=lambda index: float(scores[index]))
    result = refine_sam_mask(masks[best], image_bgr)
    # Free the model once idle so memory goes back down between runs.
    schedule_sam_release()
    return result
