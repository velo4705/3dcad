"""Synthetic textured-cube views with known cameras, for SfM validation."""

from __future__ import annotations

import cv2
import numpy as np

FACE_INDICES = (
    (0, 1, 2, 3),
    (4, 5, 6, 7),
    (0, 1, 5, 4),
    (3, 2, 6, 7),
    (0, 3, 7, 4),
    (1, 2, 6, 5),
)
CUBE = np.array(
    [
        [-0.5, -0.5, -0.5], [0.5, -0.5, -0.5],
        [0.5, 0.5, -0.5], [-0.5, 0.5, -0.5],
        [-0.5, -0.5, 0.5], [0.5, -0.5, 0.5],
        [0.5, 0.5, 0.5], [-0.5, 0.5, 0.5],
    ],
    dtype=float,
)


def camera_pose(azimuth_deg: float, elevation_deg: float = 15.0) -> tuple[np.ndarray, np.ndarray]:
    azimuth = np.deg2rad(azimuth_deg)
    elevation = np.deg2rad(elevation_deg)
    centre = 3.5 * np.array(
        [np.cos(azimuth) * np.cos(elevation), np.sin(azimuth) * np.cos(elevation), np.sin(elevation)]
    )
    forward = -centre / np.linalg.norm(centre)
    right = np.cross(forward, [0.0, 0.0, 1.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)
    rotation = np.array([right, -up, forward])
    translation = -rotation @ centre
    return rotation, translation


def intrinsics(width: int = 640, height: int = 480) -> np.ndarray:
    return np.array([[500.0, 0.0, width / 2], [0.0, 500.0, height / 2], [0.0, 0.0, 1.0]])


def _face_point(corners: np.ndarray, u: float, v: float) -> np.ndarray:
    return (
        (1 - u) * (1 - v) * corners[0]
        + u * (1 - v) * corners[1]
        + u * v * corners[2]
        + (1 - u) * v * corners[3]
    )


def render_view(
    azimuth_deg: float,
    *,
    width: int = 640,
    height: int = 480,
    seed: int = 7,
) -> np.ndarray:
    rotation, translation = camera_pose(azimuth_deg)
    K = intrinsics(width, height)
    image = np.full((height, width, 3), 255, np.uint8)
    ordered = sorted(
        enumerate(FACE_INDICES),
        key=lambda item: float(
            np.mean(((rotation @ CUBE[list(item[1])].T).T + translation)[:, 2])
        ),
        reverse=True,
    )
    for face_id, face in ordered:
        rng = np.random.default_rng(seed + face_id * 101)
        corners = CUBE[list(face)]
        camera_points = (rotation @ corners.T).T + translation
        projected = (K @ camera_points.T).T[:, :2] / camera_points[:, 2:3]
        polygon = np.rint(projected).astype(np.int32)
        colour = tuple(int(value) for value in rng.integers(110, 210, 3))
        cv2.fillConvexPoly(image, polygon, colour)
        for _ in range(800):
            u, v = rng.uniform(0.08, 0.92, 2)
            point = _face_point(corners, float(u), float(v))
            camera_point = rotation @ point + translation
            pixel = (K @ camera_point) / camera_point[2]
            centre = (int(pixel[0]), int(pixel[1]))
            radius = int(np.clip(500 * 0.035 / camera_point[2], 2, 9))
            mark = tuple(int(value) for value in rng.integers(0, 110, 3))
            cv2.circle(image, centre, radius, mark, -1)
    return image


def render_views(count: int = 8) -> list[np.ndarray]:
    return [render_view(index * 360 / count, seed=7) for index in range(count)]
