"""Dimension extraction for raster drawing datasets.

A raster alone has no scale. These adapters either read a user-supplied sidecar
spec or ask an optional Google Gemini vision model to read the dimension
annotations. Both produce the same validated spec shape; neither guesses
measurements.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.request
from pathlib import Path
from typing import Protocol

from app.convert.profile_cleanup import clean_invalid_holes
from app.convert.spec_author import UNITS

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-2.0-flash"
PROMPT = (
    "Read the dimension annotations in this engineering drawing. Return ONLY JSON "
    "with this shape: {\"units\":\"mm\",\"name\":\"part\",\"outer\":{\"shape\":\"rectangle\","
    "\"width\":100,\"height\":60},\"holes\":[{\"x\":25,\"y\":30,\"diameter\":10}],"
    "\"depth_mm\":10,\"operation\":\"extrude\"}. outer.shape may be rectangle, circle "
    "(diameter, optional center), polygon (points [[x,y],...]) or profile (points, "
    "x=radius, y=axial for revolve). Use only numbers actually printed in the image. "
    "If no dimensions are readable, return {\"error\":\"no dimension annotations found\"}."
)


def validate_spec(spec: dict) -> dict:
    """Reject incomplete or invented-looking specs before any mesh is built."""
    if not isinstance(spec, dict):
        raise ValueError("drawing spec must be a JSON object")
    if spec.get("error"):
        raise ValueError(str(spec["error"]))
    units = str(spec.get("units", "mm")).lower()
    if units not in UNITS:
        raise ValueError(f"unsupported units: {units}")
    outer = spec.get("outer")
    if not isinstance(outer, dict):
        raise ValueError("spec is missing an outer shape")
    shape = outer.get("shape")
    required = {
        "rectangle": ("width", "height"),
        "circle": ("diameter",),
        "polygon": ("points",),
        "profile": ("points",),
    }
    if shape not in required:
        raise ValueError(f"unsupported outer shape: {shape}")
    for key in required[shape]:
        if key not in outer:
            raise ValueError(f"outer shape is missing '{key}'")
    for hole in spec.get("holes", []):
        if hole.get("shape") == "polygon":
            if "points" not in hole or len(hole["points"]) < 3:
                raise ValueError("polygon hole needs at least three points")
        else:
            for key in ("x", "y", "diameter"):
                if key not in hole:
                    raise ValueError(f"hole is missing '{key}'")
    if float(spec.get("depth_mm", 10.0)) <= 0:
        raise ValueError("depth_mm must be positive")
    if spec.get("operation", "extrude") not in {"extrude", "revolve"}:
        raise ValueError("operation must be extrude or revolve")
    warnings = clean_invalid_holes(spec)
    if warnings:
        spec["cleanup_warnings"] = warnings
    return spec


class DrawingSpecExtractor(Protocol):
    name: str
    configured: bool

    def extract(self, image: Path) -> dict: ...


class ManualSpecExtractor:
    """Reads a {stem}.json spec beside the image or in a spec directory."""

    name = "manual"
    configured = True

    def __init__(self, spec_dir: Path | None = None):
        self.spec_dir = spec_dir

    def extract(self, image: Path) -> dict:
        candidates = []
        if self.spec_dir:
            # Full filename first: images.png and images.jpeg must not share a spec.
            candidates += [self.spec_dir / f"{image.name}.json",
                           self.spec_dir / f"{image.name}.spec.json",
                           self.spec_dir / f"{image.stem}.json",
                           self.spec_dir / f"{image.stem}.spec.json"]
        candidates += [image.with_suffix(".json"), image.with_suffix(".spec.json")]
        for path in candidates:
            if path.is_file():
                return validate_spec(json.loads(path.read_text()))
        raise ValueError("no manual spec found for this drawing")


class GoogleVisionSpecExtractor:
    """Optional Gemini vision reader. Requires GOOGLE_API_KEY or GEMINI_API_KEY."""

    name = "google_vision"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        self.api_key = api_key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        self.model = model or os.getenv("GOOGLE_VISION_MODEL", DEFAULT_MODEL)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def extract(self, image: Path) -> dict:
        if not self.configured:
            raise ValueError("Google vision is not configured; set GOOGLE_API_KEY")
        mime = {
            ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
            ".webp": "image/webp", ".bmp": "image/bmp", ".tif": "image/tiff",
            ".tiff": "image/tiff", ".avif": "image/avif",
        }.get(image.suffix.lower(), "image/png")
        payload = {
            "contents": [{
                "role": "user",
                "parts": [
                    {"text": PROMPT},
                    {"inlineData": {
                        "mimeType": mime,
                        "data": base64.b64encode(image.read_bytes()).decode("ascii"),
                    }},
                ],
            }],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0,
            },
        }
        endpoint = GEMINI_ENDPOINT.format(model=self.model)
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            body = json.loads(response.read())
        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise ValueError("Google vision returned no readable spec") from exc
        text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        return validate_spec(json.loads(text))


def get_extractor(source: str, spec_dir: Path | None = None) -> DrawingSpecExtractor:
    """Factory: 'manual' (default) or 'google'."""
    if source == "manual":
        return ManualSpecExtractor(spec_dir)
    if source == "google":
        return GoogleVisionSpecExtractor()
    raise ValueError(f"unknown dimension source: {source}")
