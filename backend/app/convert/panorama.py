"""Panoramic hand photos: slice a wide image into overlapping views."""

from __future__ import annotations

import numpy as np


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
