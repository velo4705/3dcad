# Dimensional verification and troubleshooting

## Verify every conversion

Given a drawing with intended size `W × H` and extrusion depth `D`:

1. `output_bbox_mm` must be `[W, H, D]` within:
   - **0.01 mm** for DXF (circles are sampled at 1024 points),
   - **0.05 mm** for SVG (paths are sampled).
2. `watertight` must be `true`. A `false` value means the converter rejected a
   topology defect; do not deliver the mesh.
3. `measurement_error_mm` compares declared DXF DIMENSION values against
   measured features (extents, diameters, edge lengths, centre spacing). It
   should be `0.0` or `null`. A large value means the drawing's annotations
   disagree with its geometry — report it, do not hide it.
4. Re-load at least one export and confirm dimensions survived:

   ```sh
   python - <<'PY'
   import trimesh
   mesh = trimesh.load("models/part.glb", force="mesh")
   print(mesh.extents, mesh.is_watertight)
   PY
   ```

5. For extrusion, `volume_mm3 ≈ polygon_area × depth`. For revolution of an
   annulus, `volume_mm3 ≈ π(r2²−r1²)·h` (within 0.1 %).

## Known, proven bounds

- Closed polylines, circles, arcs chained with lines, simple holes, old-style
  POLYLINE, full-circle arcs.
- DXF units: mm, cm, m, in, ft, yards, mils, unitless + explicit override.
- SVG physical widths: mm, cm, in, pt, px; `viewBox` offsets; Bezier/arc paths.
- Extrusions and revolutions; 1 mm to 2 m sizes; up to 500 holes (slow).
- Open, self-intersecting, empty, degenerate, tangent-hole and multi-part
  drawings are rejected with an explicit error.

## Not proven / do not assume

DWG input, splines and ellipses as solids, GD&T/tolerance semantics,
multi-body assemblies, georeferenced CRS scale, engineering sign-off.

A dimensionally correct mesh is still **not** an approved engineering model.

## Troubleshooting

| Symptom | Cause / action |
| --- | --- |
| `ImportError: libstdc++.so.6` or `libz.so.1` | Nix-style system; `scripts/convert.sh` auto-detects the GCC lib path. Or export `LD_LIBRARY_PATH` manually. |
| `raster image is not a vector drawing` | Input is a photo/scan. Supply DXF/SVG; external image-to-3D is visual only. |
| `profile is not closed` | Drawing has open edges. Close the outline in the source drawing. |
| `disjoint closed outlines` | Multiple separate parts. Convert each part as its own drawing. |
| `depth_mm must not exceed 1e+06 mm` | Sanity bound. Reduce depth. |
| `SVG width/height could not be resolved` | Percentage width; fallback assumes 1 user unit = 1 mm. Set a physical width. |
| Large `measurement_error_mm` | DIMENSION annotations disagree with geometry; inspect the drawing. |
| GLB preview blank in browser | Model URL is job-specific; reload the job from "Recent conversions" or reconvert. |

## Evidence

The full campaign (22 authored measured drawings, 10 real samples, 240
randomized cases, 387 passing backend tests) is in `docs/CAD_TEST_CAMPAIGN.md`
at the project root.
