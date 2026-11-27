"""Optional Gemini Vision adapter for reading a raster drawing into a spec.

This is deliberately a *spec extractor*, not a mesh generator: the model reads
the silhouette and holes, and the existing local converter builds the solid.
It adds no heavy dependency — the backend already uses ``httpx``.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import time
from pathlib import Path

import httpx

from app.core.config import Settings, settings

_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

_PROMPT = """You read engineering drawings. Return ONLY a JSON object, no prose.

The image is a 2D part drawing. Identify the OUTER SILHOUETTE of the actual solid
part and any enclosed HOLES. The part boundary is the continuous thick outline
that encloses material.

STRICTLY IGNORE:
- dimension lines, extension lines, leader lines and arrowheads
- all text, numbers, radius/diameter labels and notes
- dashed centre lines, hatch patterns, title blocks and sheet borders
A leader line that points at an edge is NOT part of the outline. Never connect
a part edge to a dimension label or arrowhead.

Use coordinates normalised to 0-1000, origin at the TOP-LEFT of the image:

{
  "outer": {"points": [[x, y], ...]},
  "holes": [{"points": [[x, y], ...]}],
  "note": "short description of what you saw"
}

Rules:
- "outer" must be one closed loop around the material, with 24 to 60 points.
- Trace curved edges with many points; do not cut corners or add straight
  segments between distant parts of a curve.
- No spikes, hooks or thin antennae: every vertex must lie on the real part edge.
- "holes" must only include genuinely enclosed empty regions inside the part.
- If the outline is ambiguous, return {"error": "ambiguous outline"} instead.
"""


def _clean_json(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("```", 2)[1]
        if stripped.lstrip().startswith("json"):
            stripped = stripped.lstrip()[4:]
    return stripped.strip()


def _points(value: object) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < 3:
        raise ValueError("polygon needs at least 3 points")
    result: list[list[float]] = []
    for item in value:
        if not isinstance(item, (list, tuple)) or len(item) < 2:
            raise ValueError("invalid polygon point")
        x, y = float(item[0]), float(item[1])
        result.append([min(1000.0, max(0.0, x)), min(1000.0, max(0.0, y))])
    if len(result) >= 3 and result[0] == result[-1]:
        result.pop()
    return result


def _scale(
    polygons: list[list[list[float]]],
    width_mm: float | None,
    height_mm: float | None,
) -> list[list[tuple[float, float]]]:
    """Scale normalised polygons and force the outer bbox to the exact size."""
    xs = [point[0] for polygon in polygons for point in polygon]
    ys = [point[1] for polygon in polygons for point in polygon]
    min_x, max_x, min_y, max_y = min(xs), max(xs), min(ys), max(ys)
    span_x, span_y = max_x - min_x, max_y - min_y
    if span_x <= 0 or span_y <= 0:
        raise ValueError("model returned a degenerate outline")
    target_width = width_mm if width_mm is not None else span_x
    target_height = height_mm if height_mm is not None else span_y
    factor_x, factor_y = target_width / span_x, target_height / span_y

    scaled: list[list[tuple[float, float]]] = []
    for polygon in polygons:
        scaled.append([
            (
                round((x - min_x) * factor_x, 3),
                round((max_y - y) * factor_y, 3),
            )
            for x, y in polygon
        ])
    return scaled


def extract_vision_spec(
    *,
    image_path: Path,
    width_mm: float | None,
    height_mm: float | None,
    depth_mm: float,
    name: str,
    config: Settings | None = None,
) -> tuple[dict, str]:
    """Return (spec, note). Requires GEMINI_API_KEY in the environment."""
    config = config or settings
    if not config.is_gemini_configured:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    data = image_path.read_bytes()
    mime_type = mimetypes.guess_type(image_path.name)[0] or "image/jpeg"
    payload = {
        "contents": [{
            "parts": [
                {"inline_data": {"mime_type": mime_type, "data": base64.b64encode(data).decode()}},
                {"text": _PROMPT},
            ]
        }],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0,
        },
    }
    candidates = [config.gemini_model]
    if config.gemini_fallback_models:
        candidates.extend(
            item.strip()
            for item in config.gemini_fallback_models.split(",")
            if item.strip()
        )
    if config.gemini_fallback_model:
        candidates.append(config.gemini_fallback_model)

    models: list[str] = []
    for candidate in candidates:
        if not candidate:
            continue
        bare = candidate.strip().removeprefix("models/")
        if bare and bare not in models:
            models.append(bare)

    failures: list[str] = []
    last_request_at = 0.0
    deadline = time.monotonic() + config.gemini_total_budget_seconds
    with httpx.Client(timeout=config.gemini_request_timeout_seconds) as client:
        for index, model in enumerate(models):
            remaining = deadline - time.monotonic()
            if remaining <= 1:
                failures.append("Gemini time budget exhausted")
                break

            gap = config.gemini_min_interval_seconds - (time.monotonic() - last_request_at)
            if gap > 0:
                time.sleep(min(gap, max(0.0, deadline - time.monotonic() - 0.5)))

            remaining = deadline - time.monotonic()
            if remaining <= 1:
                failures.append("Gemini time budget exhausted")
                break

            retry_after = 0.0
            body: dict | None = None
            url = _API_URL.format(model=model)
            try:
                last_request_at = time.monotonic()
                response = client.post(
                    url,
                    headers={"x-goog-api-key": config.gemini_api_key or ""},
                    json=payload,
                    timeout=min(config.gemini_request_timeout_seconds, remaining),
                )
                response.raise_for_status()
                body = response.json()
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in (401, 403):
                    raise RuntimeError("Gemini API key was rejected") from exc
                header = exc.response.headers.get("retry-after")
                if status == 429 and header:
                    try:
                        retry_after = min(3.0, float(header))
                    except ValueError:
                        pass
                detail = exc.response.text[:200].replace("\n", " ")
                failures.append(f"{model}: HTTP {status} {detail}")
            except httpx.HTTPError as exc:
                failures.append(f"{model}: request failed: {exc}")

            if body is None:
                if index < len(models) - 1:
                    delay = max(config.gemini_retry_delay_seconds, retry_after)
                    delay = min(delay, max(0.0, deadline - time.monotonic() - 0.5))
                    if delay > 0:
                        time.sleep(delay)
                continue

            try:
                parts = body.get("candidates", [{}])[0].get("content", {}).get("parts", [])
                text = "".join(
                    part.get("text", "") for part in parts if isinstance(part, dict)
                )
                if not text.strip():
                    raise ValueError("returned no text")
                parsed = json.loads(_clean_json(text))
                if not isinstance(parsed, dict):
                    raise ValueError("returned invalid JSON")
                if parsed.get("error"):
                    raise ValueError(str(parsed["error"]))

                outer = _points((parsed.get("outer") or {}).get("points"))
                hole_polygons = [
                    _points((hole or {}).get("points")) for hole in parsed.get("holes", [])
                ]
                scaled = _scale([outer, *hole_polygons], width_mm, height_mm)
            except (ValueError, TypeError, KeyError) as exc:
                failures.append(f"{model}: {exc}")
                if index < len(models) - 1 and config.gemini_retry_delay_seconds > 0:
                    delay = min(
                        config.gemini_retry_delay_seconds,
                        max(0.0, deadline - time.monotonic() - 0.5),
                    )
                    if delay > 0:
                        time.sleep(delay)
                continue

            spec = {
                "units": "mm",
                "outer": {"shape": "polygon", "points": [list(point) for point in scaled[0]]},
                "holes": [
                    {"shape": "polygon", "points": [list(point) for point in polygon]}
                    for polygon in scaled[1:]
                ],
                "operation": "extrude",
                "depth_mm": depth_mm,
                "name": name,
            }
            note = str(parsed.get("note", "")).strip()
            return spec, f"model={model}; {note}" if note else f"model={model}"

    raise RuntimeError("Gemini Vision failed: " + " | ".join(failures))
