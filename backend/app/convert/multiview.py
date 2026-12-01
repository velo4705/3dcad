"""Multi-view reconstruction without a GPU or extra dependency.

Given separate front, side and top silhouettes, intersect them in a voxel
visual hull and emit a watertight boundary-face mesh. No machine learning.
"""

from __future__ import annotations

import numpy as np
import trimesh


def silhouette_from_image(image_path: str) -> np.ndarray:
    """Extract a boolean object mask from a line-drawing or silhouette image."""
    from PIL import Image

    from app.convert.tracer_v2 import adaptive_ink, clean_ink, filled_interior

    with Image.open(image_path) as image:
        gray = np.asarray(image.convert("L"), dtype=np.float32) / 255.0
    ink = clean_ink(adaptive_ink(gray, window=31, delta=0.07))
    return ink | filled_interior(ink)


# (u_axis, v_axis) in image coords for each view's two projection planes.
VIEWS = {
    "front": ("x", "y"),  # looking along Z
    "side": ("z", "y"),  # right side, looking along X
    "top": ("x", "z"),  # looking down Y
}

_FACE_OFFSETS = (
    (-1, 0, 0), (1, 0, 0),
    (0, -1, 0), (0, 1, 0),
    (0, 0, -1), (0, 0, 1),
)


def _mask_contains(mask: np.ndarray, u: float, v: float, extent: float) -> bool:
    height, width = mask.shape
    px = int(np.clip((u + extent) / (2 * extent) * (width - 1), 0, width - 1))
    py = int(np.clip((v + extent) / (2 * extent) * (height - 1), 0, height - 1))
    # image v is downward; flip so +v is up in the reconstruction.
    py = height - 1 - py
    return bool(mask[py, px])


def visual_hull(
    views: dict[str, np.ndarray],
    resolution: int = 96,
    extent: float = 0.5,
) -> np.ndarray:
    """Intersect per-view silhouettes into a boolean occupancy grid."""
    if not views:
        raise ValueError("need at least one view")
    n = resolution
    grid = np.ones((n, n, n), dtype=bool)
    coords = (np.arange(n) + 0.5) / n * (2 * extent) - extent

    for view, mask in views.items():
        if view not in VIEWS:
            raise ValueError(f"unknown view: {view}")
        u_axis, v_axis = VIEWS[view]
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    if not grid[i, j, k]:
                        continue
                    point = {"x": coords[i], "y": coords[j], "z": coords[k]}
                    if not _mask_contains(mask, point[u_axis], point[v_axis], extent):
                        grid[i, j, k] = False
    return grid


def voxel_mesh(occupancy: np.ndarray, pitch: float, origin: tuple[float, float, float]) -> trimesh.Trimesh:
    """Emit a closed boundary-face mesh for a boolean occupancy grid."""
    occupied = {tuple(index) for index in np.argwhere(occupancy)}
    if not occupied:
        return trimesh.Trimesh()
    vertices: list[tuple[float, float, float]] = []
    faces: list[tuple[int, int, int]] = []

    def add_quad(quad: list[tuple[float, float, float]]) -> None:
        base = len(vertices)
        vertices.extend(quad)
        faces.append((base, base + 1, base + 2))
        faces.append((base, base + 2, base + 3))

    for ix, iy, iz in occupied:
        x0, x1 = ix * pitch + origin[0], (ix + 1) * pitch + origin[0]
        y0, y1 = iy * pitch + origin[1], (iy + 1) * pitch + origin[1]
        z0, z1 = iz * pitch + origin[2], (iz + 1) * pitch + origin[2]
        corners = [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        ]
        if (ix - 1, iy, iz) not in occupied:
            add_quad([corners[0], corners[4], corners[7], corners[3]])  # -X
        if (ix + 1, iy, iz) not in occupied:
            add_quad([corners[1], corners[2], corners[6], corners[5]])  # +X
        if (ix, iy - 1, iz) not in occupied:
            add_quad([corners[0], corners[1], corners[5], corners[4]])  # -Y
        if (ix, iy + 1, iz) not in occupied:
            add_quad([corners[3], corners[7], corners[6], corners[2]])  # +Y
        if (ix, iy, iz - 1) not in occupied:
            add_quad([corners[0], corners[3], corners[2], corners[1]])  # -Z
        if (ix, iy, iz + 1) not in occupied:
            add_quad([corners[4], corners[5], corners[6], corners[7]])  # +Z

    mesh = trimesh.Trimesh(vertices=np.array(vertices), faces=np.array(faces), process=True)
    mesh.fix_normals()
    trimesh.repair.fill_holes(mesh)
    return mesh


def reconstruct_multiview(
    views: dict[str, np.ndarray],
    resolution: int = 96,
    extent: float = 0.5,
) -> trimesh.Trimesh:
    occupancy = visual_hull(views, resolution, extent)
    n = occupancy.shape[0]
    pitch = (2 * extent) / n
    origin = (-extent, -extent, -extent)
    return voxel_mesh(occupancy, pitch, origin)
