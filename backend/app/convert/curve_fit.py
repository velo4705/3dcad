"""Recognise curved profiles and smooth traced outlines deterministically.

This is not machine learning: circles are fitted by least squares and contour
corners are rounded by Chaikin subdivision. Both are reproducible and cheap.
"""

from __future__ import annotations

import math

import numpy as np

Point = tuple[float, float]


def fit_circle(points: list[Point]) -> tuple[Point, float, float]:
    """Return centre, radius and normalised RMS error of an algebraic circle fit."""
    if len(points) < 4:
        raise ValueError("need at least four points to fit a circle")
    array = np.asarray(points, dtype=float)
    x, y = array[:, 0], array[:, 1]
    matrix = np.column_stack((2 * x, 2 * y, np.ones(len(x))))
    target = x**2 + y**2
    solution, *_ = np.linalg.lstsq(matrix, target, rcond=None)
    cx, cy, intercept = solution
    radius = math.sqrt(max(0.0, intercept + cx * cx + cy * cy))
    if radius <= 0:
        raise ValueError("degenerate circle fit")
    residuals = np.hypot(x - cx, y - cy) - radius
    rms = float(np.sqrt(np.mean(residuals**2)) / radius)
    return (float(cx), float(cy)), radius, rms


def _max_angular_gap(points: list[Point], centre: Point) -> float:
    """Largest angular gap between consecutive outline points around centre."""
    if len(points) < 3:
        return math.pi * 2
    angles = sorted(math.atan2(y - centre[1], x - centre[0]) for x, y in points)
    gaps = [angles[(i + 1) % len(angles)] - angles[i] for i in range(len(angles))]
    # wrap-around gap
    gaps.append(angles[0] + 2 * math.pi - angles[-1])
    return max(gaps)


def is_circle(points: list[Point], max_error: float = 0.06, max_gap_deg: float = 45.0) -> bool:
    """True when the whole outline is a densely-sampled near-perfect circle."""
    if len(points) < 12:
        return False
    try:
        centre, _, rms = fit_circle(points)
    except ValueError:
        return False
    if rms >= max_error:
        return False
    return _max_angular_gap(points, centre) <= math.radians(max_gap_deg)


def chaikin(points: list[Point], iterations: int = 2) -> list[Point]:
    """Round polygon corners while keeping the overall silhouette."""
    result = list(points)
    for _ in range(iterations):
        if len(result) < 3:
            break
        next_points: list[Point] = []
        count = len(result)
        for index in range(count):
            current = result[index]
            following = result[(index + 1) % count]
            next_points.append((
                0.75 * current[0] + 0.25 * following[0],
                0.75 * current[1] + 0.25 * following[1],
            ))
            next_points.append((
                0.25 * current[0] + 0.75 * following[0],
                0.25 * current[1] + 0.75 * following[1],
            ))
        result = next_points
    return result


def revolution_profile(points: list[Point], samples: int = 32) -> list[Point]:
    """Build a radius/Z profile for revolving a circular outline into a sphere."""
    if len(points) < 12:
        raise ValueError("outline is not circular enough to revolve")
    centre, radius, rms = fit_circle(points)
    if rms >= 0.06 or _max_angular_gap(points, centre) > math.radians(45.0):
        raise ValueError("outline is not circular enough to revolve")
    profile: list[Point] = []
    for index in range(samples + 1):
        angle = -math.pi / 2 + math.pi * index / samples
        profile.append((
            round(radius * math.cos(angle), 4),
            round(centre[1] + radius * math.sin(angle), 4),
        ))
    # Close along the revolution axis so trimesh caps the solid.
    profile.append((0.0, profile[-1][1]))
    profile.append((0.0, profile[0][1]))
    return profile
