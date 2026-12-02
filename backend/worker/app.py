"""Separate local worker for non-AI photogrammetry.

Run with OpenCV/scikit-image from requirements-worker.txt, not the Vercel
backend bundle:

    uvicorn worker.app:app --host 127.0.0.1 --port 8010
"""

from __future__ import annotations

import base64
import io
import json

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, UploadFile

from app.convert.camera_pose import orbit_pose
from app.convert.photogrammetry_sfm import reconstruct_known_poses


def _parse_crops(value: str, count: int) -> list[tuple[float, float, float, float] | None]:
    if not value or not value.strip():
        return [None] * count
    try:
        raw = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"crops must be a JSON array: {exc}") from exc
    if not isinstance(raw, list) or len(raw) != count:
        raise ValueError("supply one crop per photo")
    result: list[tuple[float, float, float, float] | None] = []
    for item in raw:
        if item is None:
            result.append(None)
            continue
        if not isinstance(item, list) or len(item) != 4:
            raise ValueError("each crop needs [x, y, width, height] in percent")
        x, y, width, height = (float(number) for number in item)
        if min(x, y) < 0 or width <= 0 or height <= 0 or x + width > 100 or y + height > 100:
            raise ValueError("crop box must stay inside the image")
        result.append((x, y, width, height))
    return result


def _apply_crop(image: np.ndarray, crop: tuple[float, float, float, float] | None) -> np.ndarray:
    if crop is None:
        return image
    height, width = image.shape[:2]
    x, y, box_w, box_h = crop
    left = max(0, round(x / 100 * width))
    top = max(0, round(y / 100 * height))
    right = min(width, round((x + box_w) / 100 * width))
    bottom = min(height, round((y + box_h) / 100 * height))
    masked = image.copy()
    masked[:top, :] = 255
    masked[bottom:, :] = 255
    masked[:, :left] = 255
    masked[:, right:] = 255
    return masked


app = FastAPI(title="3dcad photogrammetry worker")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "worker": "photogrammetry", "mode": "local-only"}


@app.post("/reconstruct")
async def reconstruct(
    files: list[UploadFile] = File(..., description="Overlapping photos of one object"),
    azimuths: str = Form(..., description="JSON array of camera azimuth degrees"),
    focal_px: float = Form(500.0, gt=0),
    elevation_deg: float = Form(15.0),
    radius: float = Form(3.5, gt=0),
    resolution: int = Form(32, ge=8, le=128),
    crops: str | None = Form(None, description="JSON array of [x,y,w,h] percent boxes"),
) -> dict:
    try:
        angles = json.loads(azimuths)
    except json.JSONDecodeError as exc:
        return {"error": f"azimuths must be a JSON array: {exc}"}
    if not isinstance(angles, list) or len(angles) != len(files) or len(files) < 2:
        return {"error": "supply one azimuth per photo, at least two photos"}
    try:
        angle_values = [float(value) for value in angles]
    except (TypeError, ValueError):
        return {"error": "azimuth values must be numbers"}

    images: list[np.ndarray] = []
    for upload in files:
        raw = await upload.read()
        image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return {"error": f"could not decode {upload.filename}"}
        images.append(image)

    try:
        crop_boxes = _parse_crops(crops or "", len(images))
    except ValueError as exc:
        return {"error": str(exc)}
    images = [_apply_crop(image, crop) for image, crop in zip(images, crop_boxes, strict=True)]

    # GrabCut on full-resolution phone photos is the dominant cost. Downscale
    # consistently and scale the calibration focal length by the same factor.
    max_dimension = max(max(image.shape[:2]) for image in images)
    scale = min(1.0, 1024.0 / max_dimension)
    if scale < 1.0:
        resized: list[np.ndarray] = []
        for image in images:
            height, width = image.shape[:2]
            resized.append(
                cv2.resize(
                    image,
                    (max(1, round(width * scale)), max(1, round(height * scale))),
                    interpolation=cv2.INTER_AREA,
                )
            )
        images = resized
        focal_px *= scale

    poses = [orbit_pose(angle, elevation_deg, radius) for angle in angle_values]
    try:
        result = reconstruct_known_poses(
            images, poses, resolution, focal_px=focal_px
        )
    except ValueError as exc:
        return {"error": str(exc)}

    buffer = io.BytesIO()
    result.mesh.export(buffer, file_type="glb")
    extents = [round(float(value), 4) for value in result.mesh.extents]
    return {
        "status": "completed",
        "watertight": bool(result.mesh.is_watertight),
        "faces": int(len(result.mesh.faces)),
        "vertices": int(len(result.mesh.vertices)),
        "extents_mm": extents,
        "volume_mm3": round(float(result.mesh.volume), 4),
        "artifacts_base64": {
            "glb": base64.b64encode(buffer.getvalue()).decode("ascii")
        },
    }
