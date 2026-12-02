"""Deterministic Structure from Motion for overlapping photos.

No learned model: SIFT features, RANSAC essential matrices, incremental PnP,
and a visual-hull mesh from recovered cameras. Requires OpenCV in the worker.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import trimesh


@dataclass
class Camera:
    R: np.ndarray
    t: np.ndarray
    K: np.ndarray
    mask: np.ndarray


@dataclass
class Reconstruction:
    mesh: trimesh.Trimesh
    points: np.ndarray
    cameras: list[Camera]
    reprojection_error: float
    inlier_ratio: float


def _intrinsics(width: int, height: int) -> np.ndarray:
    focal = max(width, height) * 1.2
    return np.array(
        [[focal, 0.0, width / 2.0], [0.0, focal, height / 2.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )


def _features(image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    detector = cv2.SIFT_create(nfeatures=8000)
    keypoints, descriptors = detector.detectAndCompute(gray, None)
    if descriptors is None or len(descriptors) < 12:
        raise ValueError("photo has too few visual features")
    return np.float32([kp.pt for kp in keypoints]), descriptors


def _ratio_matches(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    pairs = cv2.BFMatcher().knnMatch(first, second, k=2)
    good = [a for a, b in pairs if a.distance < 0.8 * b.distance]
    if len(good) < 8:
        raise ValueError("photos do not share enough features")
    return np.array(
        [(match.queryIdx, match.trainIdx) for match in good], dtype=np.int32
    )


def subject_mask(image: np.ndarray) -> np.ndarray:
    """Classical GrabCut segmentation with a colour-distance fallback."""
    height, width = image.shape[:2]
    mask = np.zeros((height, width), np.uint8)
    background = np.zeros((1, 65), np.float64)
    foreground = np.zeros((1, 65), np.float64)
    cv2.grabCut(
        image,
        mask,
        (3, 3, width - 6, height - 6),
        background,
        foreground,
        5,
        cv2.GC_INIT_WITH_RECT,
    )
    result = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD))
    coverage = float(result.mean())
    if coverage < 0.04 or coverage > 0.82:
        border = np.concatenate(
            [image[:5].reshape(-1, 3), image[-5:].reshape(-1, 3),
             image[:, :5].reshape(-1, 3), image[:, -5:].reshape(-1, 3)]
        )
        background_colour = np.median(border, axis=0)
        distance = np.linalg.norm(image.astype(float) - background_colour, axis=2)
        result = distance > 28
    return result


def _triangulate(
    points_a: np.ndarray,
    points_b: np.ndarray,
    K: np.ndarray,
    R: np.ndarray,
    t: np.ndarray,
) -> np.ndarray:
    projection_a = np.column_stack((np.eye(3), np.zeros(3)))
    projection_b = np.column_stack((R, t))
    homogeneous = cv2.triangulatePoints(
        K @ projection_a,
        K @ projection_b,
        points_a.T,
        points_b.T,
    )
    cloud = (homogeneous[:3] / homogeneous[3]).T
    return cloud


def _positive_depth(cloud: np.ndarray, R: np.ndarray, t: np.ndarray) -> np.ndarray:
    in_front = cloud[:, 2] > 0
    second = (R @ cloud.T).T + t
    return in_front & (second[:, 2] > 0)


def _project(points: np.ndarray, R: np.ndarray, t: np.ndarray, K: np.ndarray) -> np.ndarray:
    camera_points = (R @ points.T).T + t
    valid = camera_points[:, 2] > 1e-6
    projected = np.zeros((len(points), 2), float)
    projected[valid] = (K @ camera_points[valid].T).T[:, :2] / camera_points[valid, 2:3]
    return projected


def reconstruct_known_poses(
    images: list[np.ndarray],
    camera_poses: list[tuple[np.ndarray, np.ndarray]],
    resolution: int = 64,
    *,
    focal_px: float | None = None,
    masks: list[np.ndarray] | None = None,
) -> Reconstruction:
    """Visual-hull reconstruction when cameras are already calibrated."""
    if len(images) != len(camera_poses) or len(images) < 2:
        raise ValueError("one calibrated pose is required per photo")
    from skimage import measure

    if masks is not None and len(masks) != len(images):
        raise ValueError("one mask is required per photo")
    cameras: list[Camera] = []
    centres: list[np.ndarray] = []
    for index, (image, (rotation, translation)) in enumerate(
        zip(images, camera_poses, strict=True)
    ):
        K = _intrinsics(image.shape[1], image.shape[0])
        if focal_px is not None and focal_px > 0:
            K[0, 0] = K[1, 1] = float(focal_px)
        cameras.append(
            Camera(
                R=np.asarray(rotation, float),
                t=np.asarray(translation, float),
                K=K,
                mask=masks[index] if masks is not None else subject_mask(image),
            )
        )
        centres.append(-np.asarray(rotation, float).T @ np.asarray(translation, float))

    radius = float(np.median([np.linalg.norm(centre) for centre in centres]))
    extent = max(radius / 3.5, 0.2)
    n = resolution
    coords = (np.arange(n) + 0.5) / n * (2 * extent) - extent
    grid = np.array(np.meshgrid(coords, coords, coords, indexing="ij")).reshape(3, -1).T
    occupancy = np.ones((n, n, n), dtype=bool)
    for camera in cameras:
        projected = _project(grid, camera.R, camera.t, camera.K)
        height, width = camera.mask.shape
        px = np.rint(projected[:, 0]).astype(int)
        py = np.rint(projected[:, 1]).astype(int)
        inside = (px >= 0) & (px < width) & (py >= 0) & (py < height)
        visible = np.zeros(len(grid), dtype=bool)
        visible[inside] = camera.mask[py[inside], px[inside]]
        occupancy &= visible.reshape((n, n, n))

    pitch = (2 * extent) / n
    vertices, faces, _, _ = measure.marching_cubes(
        occupancy.astype(float), level=0.5, spacing=(pitch, pitch, pitch)
    )
    origin = np.array([-extent, -extent, -extent])
    mesh = trimesh.Trimesh(vertices=vertices + origin, faces=faces, process=True)
    mesh.fix_normals()
    cloud = np.array([[-extent, -extent, -extent], [extent, extent, extent]])
    return Reconstruction(mesh=mesh, points=cloud, cameras=cameras,
                          reprojection_error=0.0, inlier_ratio=1.0)


def reconstruct(
    images: list[np.ndarray],
    resolution: int = 64,
    *,
    focal_px: float | None = None,
    camera_poses: list[tuple[np.ndarray, np.ndarray]] | None = None,
) -> Reconstruction:
    """Reconstruct a mesh from 2+ overlapping photos.

    A calibrated focal length in pixels greatly improves pose accuracy; without
    it, a rough field-of-view estimate is used. If calibrated camera poses are
    supplied, the deterministic visual-hull path is used instead of SfM.
    """
    if camera_poses is not None:
        return reconstruct_known_poses(
            images, camera_poses, resolution, focal_px=focal_px
        )
    if len(images) < 2:
        raise ValueError("at least two overlapping photos are required")
    for image in images:
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("photos must be colour images")

    keypoints: list[np.ndarray] = []
    descriptors: list[np.ndarray] = []
    cameras: list[Camera] = []
    for image in images:
        points, description = _features(image)
        keypoints.append(points)
        descriptors.append(description)
        K = _intrinsics(image.shape[1], image.shape[0])
        if focal_px is not None and focal_px > 0:
            K[0, 0] = K[1, 1] = float(focal_px)
        cameras.append(
            Camera(
                R=np.eye(3),
                t=np.zeros(3),
                K=K,
                mask=subject_mask(image),
            )
        )

    # Initial pair: the pair with the most ratio-test matches.
    best_pair: tuple[int, int, np.ndarray] | None = None
    for second in range(1, len(images)):
        try:
            matches = _ratio_matches(descriptors[0], descriptors[second])
        except ValueError:
            continue
        if best_pair is None or len(matches) > len(best_pair[2]):
            best_pair = (0, second, matches)
    if best_pair is None:
        raise ValueError("no overlapping photo pair found")
    first_index, second_index, pair_matches = best_pair

    points_a = keypoints[first_index][pair_matches[:, 0]]
    points_b = keypoints[second_index][pair_matches[:, 1]]
    fundamental, fundamental_mask = cv2.findFundamentalMat(
        points_a, points_b, cv2.FM_RANSAC, 2.0
    )
    if fundamental is None or fundamental_mask is None:
        raise ValueError("could not estimate the fundamental matrix")
    essential = cameras[first_index].K.T @ fundamental @ cameras[second_index].K
    _, rotation, translation, pose_mask = cv2.recoverPose(
        essential, points_a, points_b, cameras[first_index].K
    )
    if int(pose_mask.sum()) < 10:
        raise ValueError("camera pose recovery failed")
    translation = translation.ravel()
    if np.linalg.norm(translation) > 0:
        translation = translation / np.linalg.norm(translation)

    pose_mask_values = pose_mask.ravel() > 0
    matched_a = points_a[pose_mask_values]
    matched_b = points_b[pose_mask_values]
    cloud = _triangulate(
        matched_a,
        matched_b,
        cameras[first_index].K,
        rotation,
        translation,
    )
    valid = _positive_depth(cloud, rotation, translation)
    projected_first = _project(cloud, np.eye(3), np.zeros(3), cameras[first_index].K)
    projected_second = _project(cloud, rotation, translation, cameras[second_index].K)
    valid &= (
        (np.linalg.norm(projected_first - matched_a, axis=1) < 5.0)
        & (np.linalg.norm(projected_second - matched_b, axis=1) < 5.0)
    )
    cloud = cloud[valid]
    if len(cloud) < 8:
        raise ValueError("initial pair produced too few 3D points")
    cameras[second_index].R = rotation
    cameras[second_index].t = translation

    initial_matches = pair_matches[pose_mask_values]
    initial_matches = initial_matches[valid]
    cloud_by_camera: dict[int, dict[int, int]] = {
        first_index: {
            int(reference_id): index
            for index, reference_id in enumerate(initial_matches[:, 0])
        },
        second_index: {
            int(train_id): index
            for index, train_id in enumerate(initial_matches[:, 1])
        },
    }
    errors: list[float] = []
    solved = {first_index, second_index}

    for index in range(len(images)):
        if index in solved:
            continue
        best_reference: int | None = None
        best_links = 0
        best_matches: np.ndarray | None = None
        for reference in solved:
            try:
                candidate_matches = _ratio_matches(descriptors[reference], descriptors[index])
            except ValueError:
                continue
            links = sum(
                1 for reference_id in candidate_matches[:, 0]
                if int(reference_id) in cloud_by_camera[reference]
            )
            if links > best_links:
                best_reference = reference
                best_links = links
                best_matches = candidate_matches
        if best_reference is None or best_matches is None or best_links < 6:
            raise ValueError(f"photo {index} has too few links to the reconstructed points")

        reference_cloud = cloud_by_camera[best_reference]
        cloud_by_camera[index] = {}
        object_points: list[np.ndarray] = []
        image_points: list[np.ndarray] = []
        for reference_id, current_id in best_matches:
            cloud_index = reference_cloud.get(int(reference_id))
            if cloud_index is not None:
                object_points.append(cloud[cloud_index])
                image_points.append(keypoints[index][current_id])
                cloud_by_camera[index][int(current_id)] = cloud_index
        success, rvec, tvec, inliers = cv2.solvePnPRansac(
            np.array(object_points, dtype=np.float64),
            np.array(image_points, dtype=np.float32),
            cameras[best_reference].K,
            None,
            reprojectionError=5.0,
            iterationsCount=300,
            confidence=0.99,
        )
        if not success or inliers is None or len(inliers) < 6:
            fallback, rvec, tvec = cv2.solvePnP(
                np.array(object_points, dtype=np.float64),
                np.array(image_points, dtype=np.float32),
                cameras[best_reference].K,
                None,
            )
            if not fallback:
                raise ValueError(f"could not solve camera pose for photo {index}")
            inliers = np.arange(len(object_points)).reshape(-1, 1)
        solved_rotation, _ = cv2.Rodrigues(rvec)
        cameras[index].R = solved_rotation
        cameras[index].t = tvec.ravel()
        object_array = np.array(object_points, dtype=np.float64)
        image_array = np.array(image_points, dtype=np.float32)
        inlier_ids = inliers.ravel()
        projected_inliers = _project(
            object_array[inlier_ids], solved_rotation, cameras[index].t, cameras[best_reference].K
        )
        errors.extend(
            float(value)
            for value in np.linalg.norm(projected_inliers - image_array[inlier_ids], axis=1)
        )

        projected_a = keypoints[best_reference][best_matches[:, 0]]
        projected_b = keypoints[index][best_matches[:, 1]]
        triangulated = _triangulate(
            projected_a,
            projected_b,
            cameras[best_reference].K,
            solved_rotation,
            cameras[index].t,
        )
        accepted = _positive_depth(triangulated, solved_rotation, cameras[index].t)
        projected_reference = _project(
            triangulated, np.eye(3), np.zeros(3), cameras[best_reference].K
        )
        projected_current = _project(
            triangulated, solved_rotation, cameras[index].t, cameras[best_reference].K
        )
        accepted &= (
            (np.linalg.norm(projected_reference - projected_a, axis=1) < 5.0)
            & (np.linalg.norm(projected_current - projected_b, axis=1) < 5.0)
        )
        solved.add(index)
        for local_index, reference_id in enumerate(best_matches[:, 0]):
            if not accepted[local_index]:
                continue
            reference_id = int(reference_id)
            if reference_id in reference_cloud:
                continue
            cloud_index = len(cloud)
            reference_cloud[reference_id] = cloud_index
            cloud_by_camera[index][int(best_matches[local_index, 1])] = cloud_index
            cloud = np.vstack((cloud, triangulated[local_index]))

    reprojection_error = float(np.mean(errors)) if errors else 0.0

    # Remove long-range triangulation outliers before defining the volume.
    lower_quantile = np.quantile(cloud, 0.02, axis=0)
    upper_quantile = np.quantile(cloud, 0.98, axis=0)
    inlier_cloud = np.all(
        (cloud >= lower_quantile) & (cloud <= upper_quantile), axis=1
    )
    if int(inlier_cloud.sum()) >= 8:
        cloud = cloud[inlier_cloud]

    minimum = cloud.min(axis=0)
    maximum = cloud.max(axis=0)
    span = maximum - minimum
    padding = np.maximum(span * 0.12, 0.1)
    lower = minimum - padding
    upper = maximum + padding
    n = resolution
    pitch = np.max(upper - lower) / n
    centre = (lower + upper) / 2
    half = pitch * n / 2
    coords = (np.arange(n) + 0.5) * pitch - half
    occupancy = np.ones((n, n, n), dtype=bool)
    for camera in cameras:
        grid = np.array(
            np.meshgrid(coords, coords, coords, indexing="ij")
        ).reshape(3, -1).T + centre
        projected = _project(grid, camera.R, camera.t, camera.K)
        height, width = camera.mask.shape
        px = np.rint(projected[:, 0]).astype(int)
        py = np.rint(projected[:, 1]).astype(int)
        inside = (
            (px >= 0) & (px < width) & (py >= 0) & (py < height)
        )
        visible = np.zeros(len(grid), dtype=bool)
        visible[inside] = camera.mask[py[inside], px[inside]]
        occupancy &= visible.reshape((n, n, n))

    # Marching cubes gives a closed isosurface; voxel boundary faces leave
    # T-junctions that can fail watertight checks on complex occupancy grids.
    from skimage import measure

    try:
        vertices, faces, _, _ = measure.marching_cubes(
            occupancy.astype(float), level=0.5, spacing=(pitch, pitch, pitch)
        )
    except ValueError as exc:
        raise ValueError("photos did not define a closed 3D volume") from exc
    vertices = vertices + (centre - half)
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=True)
    mesh.fix_normals()
    return Reconstruction(
        mesh=mesh,
        points=cloud,
        cameras=cameras,
        reprojection_error=reprojection_error,
        inlier_ratio=float(np.clip(len(cloud) / max(1, len(keypoints[0])), 0, 1)),
    )
