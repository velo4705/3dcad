"""Video sweep frame extraction and hand reconstruction."""

from __future__ import annotations

import tempfile
from pathlib import Path

import cv2
import numpy as np
import trimesh

from app.convert.hand_service import detect_hands, reconstruct_hand
from app.convert.hand_silhouette import segment_forearm


def extract_video_frames(content: bytes, max_frames: int = 12) -> list[np.ndarray]:
    """Read evenly spaced frames from an uploaded video."""
    if max_frames < 2:
        raise ValueError("at least two sweep frames are required")
    suffix = ".mp4"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
        handle.write(content)
        path = Path(handle.name)
    try:
        capture = cv2.VideoCapture(str(path))
        if not capture.isOpened():
            raise ValueError("could not open the video file")
        count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        frames: list[np.ndarray] = []
        if count > 0:
            wanted = np.linspace(0, count - 1, min(max_frames, count), dtype=int)
            for index in wanted:
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(index))
                success, frame = capture.read()
                if success and frame is not None:
                    frames.append(frame)
        else:
            while len(frames) < max_frames:
                success, frame = capture.read()
                if not success or frame is None:
                    break
                frames.append(frame)
        capture.release()
    finally:
        path.unlink(missing_ok=True)
    if len(frames) < 2:
        raise ValueError("video did not contain at least two readable frames")
    return frames


def reconstruct_hand_video(
    content: bytes,
    *,
    detail: str = "balanced",
    target_length_mm: float = 180.0,
    forearm_mm: float = 120.0,
    max_frames: int = 12,
) -> tuple[trimesh.Trimesh, dict]:
    """Reconstruct the strongest hand detection across a sweep video."""
    frames = extract_video_frames(content, max_frames)
    best_frame: np.ndarray | None = None
    best_area = -1.0
    detections = 0
    for frame in frames:
        hands = detect_hands(frame)
        detections += len(hands)
        for hand in hands:
            if hand["bbox_area"] > best_area:
                best_area = hand["bbox_area"]
                best_frame = frame
    if best_frame is None:
        # No hand in the sweep: use the frame with the largest forearm region.
        for frame in frames:
            try:
                area = float(segment_forearm(frame).sum())
            except ValueError:
                continue
            if area > best_area:
                best_area = area
                best_frame = frame
    if best_frame is None:
        raise ValueError("no hand or forearm found in the video frames")
    assert best_frame is not None
    mesh, meta = reconstruct_hand(
        [best_frame],
        detail=detail,
        target_length_mm=target_length_mm,
        forearm_mm=forearm_mm,
    )
    meta.update({
        "video_frames_analysed": len(frames),
        "video_hand_detections": detections,
        "sweep_best_frame_area": round(float(best_area), 5),
        "source": "video-sweep",
    })
    return mesh, meta
