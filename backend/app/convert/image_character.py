"""Cheap checks for whether a raster looks like a clean technical drawing."""

from __future__ import annotations

import io

import numpy as np
from PIL import Image


def looks_like_figure(content: bytes) -> bool:
    """Detect shaded/figure-like input where silhouette extrusion is insufficient."""
    try:
        with Image.open(io.BytesIO(content)) as image:
            rgb = np.asarray(image.convert("RGB").resize((128, 128)), dtype=np.float32) / 255
    except Exception:
        return False
    maximum = rgb.max(axis=2)
    minimum = rgb.min(axis=2)
    saturation = np.where(maximum > 0, (maximum - minimum) / np.maximum(maximum, 1e-6), 0)
    return float(saturation.mean()) > 0.10 or float(rgb.std()) > 0.30
