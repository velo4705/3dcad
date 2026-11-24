#!/usr/bin/env python3
"""Headless PNG preview of a converted 3D mesh — no browser, GPU or display.

Pure NumPy/Pillow software rasterizer with a z-buffer and Lambert shading.
Useful when an agent needs a visual artifact but has no interactive canvas.

    python render_preview.py part.glb out.png --result result.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw

BG = (10, 18, 32)
GRID = (24, 40, 60)
BASE_COLOR = np.array([56, 176, 168], dtype=float)
LIGHT = np.array([0.45, 0.85, 0.55], dtype=float)
LIGHT /= np.linalg.norm(LIGHT)


def load_mesh(path: Path, max_faces: int) -> tuple[np.ndarray, np.ndarray]:
    mesh = trimesh.load(path, force="mesh")
    vertices = np.asarray(mesh.vertices, dtype=float)
    faces = np.asarray(mesh.faces, dtype=int)
    if len(faces) == 0:
        raise ValueError("mesh has no faces")
    # Previews cap face count so a 500-hole plate does not take minutes.
    # Stride-sampling faces would tear the surface apart, so simplify properly
    # when the optional decimation backend is available; otherwise render all.
    if len(faces) > max_faces:
        try:
            simplified = mesh.simplify_quadric_decimation(face_count=max_faces)
            vertices = np.asarray(simplified.vertices, dtype=float)
            faces = np.asarray(simplified.faces, dtype=int)
        except Exception as exc:  # pragma: no cover - optional dependency
            print(
                f"warning: mesh simplification unavailable ({exc}); "
                f"rendering all {len(faces)} faces",
                file=sys.stderr,
            )
    return vertices, faces


def shaded_color(faces: np.ndarray, vertices: np.ndarray) -> np.ndarray:
    a, b, c = vertices[faces[:, 0]], vertices[faces[:, 1]], vertices[faces[:, 2]]
    normals = np.cross(b - a, c - a)
    lengths = np.linalg.norm(normals, axis=1)
    lengths[lengths == 0] = 1.0
    normals /= lengths[:, None]
    brightness = 0.28 + 0.72 * np.abs(normals @ LIGHT)
    return np.clip(BASE_COLOR[None, :] * brightness[:, None], 0, 255).astype(np.uint8)


def rasterize(
    vertices: np.ndarray,
    faces: np.ndarray,
    width: int,
    height: int,
    azimuth: float,
    elevation: float,
    colors: np.ndarray,
) -> np.ndarray:
    center = (vertices.max(axis=0) + vertices.min(axis=0)) / 2.0
    extent = float(np.max(vertices.max(axis=0) - vertices.min(axis=0)))
    if extent <= 0:
        extent = 1.0
    normalized = (vertices - center) / extent * 2.4

    az, el = math.radians(azimuth), math.radians(elevation)
    eye = np.array([math.cos(el) * math.sin(az), math.sin(el), math.cos(el) * math.cos(az)])
    forward = -eye
    right = np.cross(forward, np.array([0.0, 1.0, 0.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, forward)

    x = normalized @ right
    y = normalized @ up
    z = normalized @ forward  # larger = farther from the eye
    pixels_per_unit = min(width, height) / 3.3
    px = width / 2 + x * pixels_per_unit
    py = height / 2 - y * pixels_per_unit

    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    for gx in range(0, width, 64):
        draw.line([(gx, 0), (gx, height)], fill=GRID, width=1)
    for gy in range(0, height, 64):
        draw.line([(0, gy), (width, gy)], fill=GRID, width=1)
    pixels = np.asarray(image).copy()
    depth = np.full((height, width), np.inf)

    for index, (i0, i1, i2) in enumerate(faces):
        x0, y0, x1, y1, x2, y2 = px[i0], py[i0], px[i1], py[i1], px[i2], py[i2]
        area = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(area) < 1e-9:
            continue
        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(width - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(height - 1, int(math.ceil(max(y0, y1, y2))))
        if min_x > max_x or min_y > max_y:
            continue

        xs = np.arange(min_x, max_x + 1)[None, :]
        ys = np.arange(min_y, max_y + 1)[:, None]
        w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) / area
        w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            continue

        triangle_depth = w0 * z[i0] + w1 * z[i1] + w2 * z[i2]
        target = depth[min_y : max_y + 1, min_x : max_x + 1]
        closer = inside & (triangle_depth < target)
        if not closer.any():
            continue
        target[closer] = triangle_depth[closer]
        region = pixels[min_y : max_y + 1, min_x : max_x + 1]
        region[closer] = colors[index]

    return pixels


def write_caption(path: Path, width: int, result: dict | None) -> None:
    image = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(image)
    title = "2D -> 3D conversion preview"
    subtitle = "Illustrative render - verify dimensions from the JSON result"
    if result:
        title = str(result.get("name") or result.get("source_filename") or title)
        bbox = result.get("output_bbox_mm")
        if bbox:
            subtitle = "bbox (mm): " + " x ".join(f"{float(v):g}" for v in bbox)
            if result.get("watertight"):
                subtitle += "  |  watertight"
    draw.rectangle([0, 0, width, 34], fill=(8, 14, 26))
    draw.text((12, 9), title, fill=(190, 235, 230))
    draw.text((12, image.height - 22), subtitle, fill=(150, 175, 190))
    image.save(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a headless PNG preview of a converted mesh")
    parser.add_argument("mesh", type=Path, help="Input .glb, .obj or .stl")
    parser.add_argument("output", type=Path, help="Output .png")
    parser.add_argument("--result", type=Path, default=None, help="ConversionResult JSON for the caption")
    parser.add_argument("--width", type=int, default=900)
    parser.add_argument("--height", type=int, default=700)
    parser.add_argument("--azimuth", type=float, default=35.0)
    parser.add_argument("--elevation", type=float, default=25.0)
    parser.add_argument("--max-faces", type=int, default=60000)
    args = parser.parse_args()

    vertices, faces = load_mesh(args.mesh, args.max_faces)
    colors = shaded_color(faces, vertices)
    pixels = rasterize(vertices, faces, args.width, args.height, args.azimuth, args.elevation, colors)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).save(args.output)

    result = json.loads(args.result.read_text()) if args.result else None
    write_caption(args.output, args.width, result)
    print(f"wrote {args.output} ({args.output.stat().st_size} bytes, {len(faces)} faces)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
