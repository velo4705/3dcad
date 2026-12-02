"""CPU plane-sweep depth fusion for calibrated photo sets.

Instead of rectifying stereo pairs, candidate 3D points are projected into the
other view and compared photometrically. No learned depth model.
"""

from __future__ import annotations

import cv2
import numpy as np
import trimesh

Pose = tuple[np.ndarray, np.ndarray]


def _scaled_intrinsics(
    K: np.ndarray, width: int, height: int, source_width: int, source_height: int
) -> np.ndarray:
    scaled = K.copy()
    sx, sy = width / source_width, height / source_height
    scaled[0, 0] *= sx
    scaled[1, 1] *= sy
    scaled[0, 2] *= sx
    scaled[1, 2] *= sy
    return scaled


def plane_sweep_depth(
    left: np.ndarray,
    right: np.ndarray,
    K: np.ndarray,
    left_pose: Pose,
    right_pose: Pose,
    left_mask: np.ndarray,
    max_width: int = 256,
    min_depth: float = 2.0,
    max_depth: float = 6.0,
    steps: int = 64,
    max_error: float = 15.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Return low-resolution depth, valid mask, scaled K and left pose."""
    scale = min(1.0, max_width / left.shape[1])
    width = max(8, round(left.shape[1] * scale))
    height = max(8, round(left.shape[0] * scale))
    small_left = cv2.resize(left, (width, height), interpolation=cv2.INTER_AREA)
    small_right = cv2.resize(right, (width, height), interpolation=cv2.INTER_AREA)
    small_mask = cv2.resize(
        left_mask.astype(np.uint8), (width, height), interpolation=cv2.INTER_NEAREST
    ).astype(bool)
    Ks = _scaled_intrinsics(K, width, height, left.shape[1], left.shape[0])

    R0, t0 = left_pose
    R1, t1 = right_pose
    ys, xs = np.mgrid[0:height, 0:width]
    rays = np.linalg.inv(Ks) @ np.vstack((xs.ravel(), ys.ravel(), np.ones(width * height)))

    best_error = np.full(width * height, np.inf)
    best_depth = np.zeros(width * height)
    for depth in np.linspace(min_depth, max_depth, steps):
        world = R0.T @ (rays * depth - t0[:, None])
        camera = R1 @ world + t1[:, None]
        in_front = camera[2] > 0.1
        px = Ks[0, 0] * camera[0] / np.maximum(camera[2], 1e-6) + Ks[0, 2]
        py = Ks[1, 1] * camera[1] / np.maximum(camera[2], 1e-6) + Ks[1, 2]
        sampled = cv2.remap(
            small_right,
            px.reshape(height, width).astype(np.float32),
            py.reshape(height, width).astype(np.float32),
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(255, 255, 255),
        )
        error = np.mean(
            np.abs(sampled.reshape(-1, 3).astype(float) - small_left.reshape(-1, 3).astype(float)),
            axis=1,
        )
        error[~in_front] = np.inf
        improved = error < best_error
        best_error[improved] = error[improved]
        best_depth[improved] = depth

    valid = small_mask.ravel() & (best_error < max_error) & np.isfinite(best_error)
    return best_depth.reshape(height, width), valid.reshape(height, width), Ks, left_pose


def backproject_depth(
    depth: np.ndarray,
    valid: np.ndarray,
    K: np.ndarray,
    pose: Pose,
) -> np.ndarray:
    ys, xs = np.nonzero(valid)
    if len(xs) == 0:
        return np.empty((0, 3), float)
    rays = np.linalg.inv(K) @ np.vstack((xs, ys, np.ones(len(xs))))
    camera_points = rays * depth[ys, xs]
    R, t = pose
    return (R.T @ (camera_points - t[:, None])).T


def fuse_to_mesh(
    clouds: list[np.ndarray],
    resolution: int = 48,
) -> trimesh.Trimesh:
    cloud = np.vstack([points for points in clouds if len(points)])
    if len(cloud) < 8:
        raise ValueError("depth fusion produced too few 3D points")
    low = np.quantile(cloud, 0.02, axis=0)
    high = np.quantile(cloud, 0.98, axis=0)
    cloud = cloud[np.all((cloud >= low) & (cloud <= high), axis=1)]
    if len(cloud) < 8:
        raise ValueError("depth fusion produced too few inlier points")
    span = float(np.max(high - low))
    pitch = span / resolution
    indices = np.clip(np.floor((cloud - low) / pitch).astype(int), 0, resolution - 1)
    occupancy = np.zeros((resolution, resolution, resolution), dtype=bool)
    occupancy[indices[:, 0], indices[:, 1], indices[:, 2]] = True
    from skimage import measure

    vertices, faces, _, _ = measure.marching_cubes(
        occupancy.astype(float), level=0.5, spacing=(pitch, pitch, pitch)
    )
    mesh = trimesh.Trimesh(vertices=vertices + low, faces=faces, process=True)
    mesh.fix_normals()
    return mesh


def reconstruct_depth_fusion(
    images: list[np.ndarray],
    masks: list[np.ndarray],
    K: np.ndarray,
    poses: list[Pose],
    resolution: int = 48,
    max_width: int = 256,
) -> trimesh.Trimesh:
    """Fuse adjacent calibrated photo pairs into one closed mesh."""
    if len(images) != len(poses) or len(images) < 2:
        raise ValueError("one calibrated pose is required per photo")
    clouds: list[np.ndarray] = []
    for index in range(len(images) - 1):
        depth, valid, scaled_K, left_pose = plane_sweep_depth(
            images[index], images[index + 1], K, poses[index], poses[index + 1],
            masks[index], max_width=max_width,
        )
        clouds.append(backproject_depth(depth, valid, scaled_K, left_pose))
    return fuse_to_mesh(clouds, resolution)
