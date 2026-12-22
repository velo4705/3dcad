"""Panoramic hand photos: wide-image tiles and equirectangular views."""

from __future__ import annotations

import math

import cv2
import numpy as np


def is_equirectangular(image_bgr: np.ndarray, tolerance: float = 0.12) -> bool:
    """Whether a photo has the 2:1 shape of a 360 equirectangular panorama."""
    height, width = image_bgr.shape[:2]
    if height <= 0:
        return False
    return abs(width / height - 2.0) <= tolerance


def panorama_tiles(
    image_bgr: np.ndarray, max_tiles: int = 6
) -> list[tuple[int, np.ndarray]]:
    """Split a wide panorama into overlapping square-ish tiles.

    Returns ``(x_offset, tile)`` pairs. A normal (non-wide) photo is returned
    as a single tile, so the same code path handles both.
    """
    height, width = image_bgr.shape[:2]
    if width <= int(1.4 * height):
        return [(0, image_bgr)]
    # Very wide panoramas need wider tiles so the capped number still overlaps.
    tile_width = min(
        width, max(int(0.9 * height), int(np.ceil(width / max_tiles / 0.8)))
    )
    count = max(
        2,
        min(
            max_tiles,
            int(np.ceil((width - tile_width) / max(tile_width * 0.8, 1))) + 1,
        ),
    )
    span = width - tile_width
    tiles: list[tuple[int, np.ndarray]] = []
    for index in range(count):
        # Even spacing so the final tile reaches the right edge exactly.
        x = span if index == count - 1 else int(round(index * span / (count - 1)))
        tiles.append((x, image_bgr[:, x : x + tile_width]))
        if x + tile_width >= width:
            break
    return tiles


def equirectangular_views(
    image_bgr: np.ndarray,
    yaws_deg: tuple[float, ...] = (0, 60, 120, 180, 240, 300),
    fov_deg: float = 90.0,
    out_size: int | None = None,
) -> list[tuple[float, np.ndarray]]:
    """Unwrap a 360 panorama into perspective views at the given yaw angles.

    Each output pixel is a camera ray, rotated by the yaw, converted to
    longitude/latitude and looked up in the equirectangular source. Returns
    ``(yaw_deg, view)`` pairs.
    """
    height, width = image_bgr.shape[:2]
    size = out_size or max(64, min(width // 2, height))
    focal = (size / 2.0) / math.tan(math.radians(fov_deg) / 2.0)
    xx, yy = np.meshgrid(
        np.arange(size, dtype=np.float64) - size / 2.0,
        np.arange(size, dtype=np.float64) - size / 2.0,
    )
    # Camera space: x right, y down, z forward.
    ray_x = xx
    ray_y = yy
    ray_z = np.full_like(xx, focal)

    views: list[tuple[float, np.ndarray]] = []
    for yaw in yaws_deg:
        theta = math.radians(yaw)
        cos_t, sin_t = math.cos(theta), math.sin(theta)
        rotated_x = ray_x * cos_t + ray_z * sin_t
        rotated_z = -ray_x * sin_t + ray_z * cos_t
        longitude = np.arctan2(rotated_x, rotated_z)
        latitude = np.arctan2(-ray_y, np.hypot(rotated_x, rotated_z))
        map_x = ((longitude / (2 * np.pi)) + 0.5) * (width - 1)
        map_y = (0.5 - latitude / np.pi) * (height - 1)
        view = cv2.remap(
            image_bgr,
            map_x.astype(np.float32),
            map_y.astype(np.float32),
            interpolation=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_WRAP,
        )
        views.append((float(yaw), view))
    return views
