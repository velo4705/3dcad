"""Non-AI photogrammetry: feature-based camera solving + visual-hull mesh.

This is deterministic Structure from Motion: no learned model, no generative
prior. It needs overlapping photos of a stationary object and OpenCV.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import trimesh

from app.convert.multiview import voxel_mesh


@dataclass
class Camera:
    """Pinhole camera with an approximate intrinsic matrix."""

    R: np.ndarray
    t: np.ndarray
    K: np.ndarray
    image: np.ndarray
    mask: np.ndarray


def _intrinsics(width: int, height: int) -> np.ndarray:
    focal = max(width, height) * 1.2
    return np.array([[focal, 0, width / 2], [0, focal, height / 2], [0, 0, 1]], float)


def _features(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    sift = cv2.SIFT_create(nfeatures=3000)
    keypoints, descriptors = sift.detectAndCompute(gray, None)
    if descriptors is None or len(descriptors) < 8:
        raise ValueError("not enough visual features in this photo")
    return np.float32([kp.pt for kp in keypoints]), descriptors


def _match(descriptors_a: np.ndarray, descriptors_b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    matches = cv2.BFMatcher().knnMatch(descriptors_a, descriptors_b, k=2)
    good = [first for first, second in matches if first.distance < 0.75 * second.distance]
    if len(good) < 8:
        raise ValueError("not enough matching features between photos")
    source = np.array(
        [good[index].queryIdx for index in range(len(good))], dtype=np.int32
    )
    target = np.array(
        [good[index].trainIdx for index in range(len(good))], dtype=np.int32
    )
    return source, target


def _relative_pose(
    points_a: np.ndarray,
    points_b: np.ndarray,
    K: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    fundamental, inliers = cv2.findFundamentalMat(points_a, points_b, cv2.FM_RANSAC, 2.0)
    if fundamental is None or inliers is None or int(inliers.sum()) < 8:
        raise ValueError("could not estimate a camera pose from these photos")
    essential = K.T @ fundamental @ K
    _, rotation, translation, mask = cv2.recoverPose(essential, points_a, points_b, K)
    if int(mask.sum()) < 8:
        raise ValueError("camera pose recovery failed")
    triangulated = cv2.triangulatePoints(
        np.column_stack((np.eye(3), np.zeros(3))),
        np.column_stack((rotation, translation.ravel())),
        points_a[mask.ravel() > 0].T,
        points_b[mask.ravel() > 0].T,
    )
    return rotation, translation.ravel(), triangulated[:3] / triangulated[3]


def _subject_mask(image: np.ndarray) -> np.ndarray:
    """GrabCut is a classical colour-model segmentation, not a learned model."""
    height, width = image.shape[:2]
    mask = np.zeros((height, width), np.uint8)
    background = np.zeros((1, 65), np.float64)
    foreground = np.zeros((1, 65), np.float64)
    rectangle = (2, 2, width - 4, height - 4)
    cv2.grabCut(image, mask, rectangle, background, foreground, 4, cv2.GC_INIT_WITH_RECT)
    return np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD))


def reconstruct_photos(images: list[np.ndarray], resolution: int = 64) -> trimesh.Trimesh:
    """Estimate cameras from overlapping photos and intersect their silhouettes."""
    if len(images) < 2:
        raise ValueError("photogrammetry needs at least two overlapping photos")
    cameras: list[Camera] = []
    keypoints: list[np.ndarray] = []
    descriptors: list[np.ndarray] = []

    for image in images:
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("photos must be colour images")
        points, description = _features(image)
        keypoints.append(points)
        descriptors.append(description)
        cameras.append(
            Camera(
                R=np.eye(3),
                t=np.array([0.0, 0.0, 1.0]),
                K=_intrinsics(image.shape[1], image.shape[0]),
                image=image,
                mask=_subject_mask(image),
            )
        )

    known_3d: np.ndarray | None = None
    for index in range(1, len(cameras)):
        source, target = _match(descriptors[0], descriptors[index])
        rotation, translation, points_3d = _relative_pose(
            keypoints[0][source], keypoints[index][target], cameras[0].K
        )
        if known_3d is None:
            known_3d = points_3d
        cameras[index].R = rotation
        cameras[index].t = translation * 0.1 + np.array([0.0, 0.0, 1.0])

    extent = 0.5
    n = resolution
    coords = (np.arange(n) + 0.5) / n * (2 * extent) - extent
    occupancy = np.ones((n, n, n), dtype=bool)
    for camera in cameras:
        for ix in range(n):
            for iy in range(n):
                for iz in range(n):
                    if not occupancy[ix, iy, iz]:
                        continue
                    point = np.array([coords[ix], coords[iy], coords[iz]], float)
                    camera_point = camera.R @ point + camera.t
                    if camera_point[2] <= 0:
                        occupancy[ix, iy, iz] = False
                        continue
                    projected = camera.K @ camera_point
                    px = int(projected[0] / projected[2])
                    py = int(projected[1] / projected[2])
                    height, width = camera.mask.shape
                    if not (0 <= px < width and 0 <= py < height) or not camera.mask[py, px]:
                        occupancy[ix, iy, iz] = False

    pitch = (2 * extent) / n
    return voxel_mesh(occupancy, pitch, (-extent, -extent, -extent))
