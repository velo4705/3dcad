"""Orbit camera poses for calibrated photo sets (no learned model)."""

from __future__ import annotations

import numpy as np


def orbit_pose(
    azimuth_deg: float,
    elevation_deg: float = 15.0,
    radius: float = 3.5,
) -> tuple[np.ndarray, np.ndarray]:
    """World-to-camera rotation and translation for a camera around the origin."""
    azimuth = np.deg2rad(azimuth_deg)
    elevation = np.deg2rad(elevation_deg)
    centre = radius * np.array([
        np.cos(azimuth) * np.cos(elevation),
        np.sin(azimuth) * np.cos(elevation),
        np.sin(elevation),
    ])
    forward = -centre / np.linalg.norm(centre)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    rotation = np.array([right, -up, forward])
    translation = -rotation @ centre
    return rotation, translation
