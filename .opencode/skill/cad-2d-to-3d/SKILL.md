---
name: cad-2d-to-3d
description: Convert 2D CAD drawings (DXF/SVG) into dimensionally-correct 3D meshes (OBJ/GLB/STL). Use when asked to turn a 2D diagram, floor plan, part drawing, sketch, or SVG into a 3D model, or to check that generated geometry matches drawing dimensions. Covers the local vector converter, optional Blender MCP / Rodin / Claude Design routes, and Three.js scene generation.
---

# 2D → 3D CAD conversion (MFG VisualIQ)

There is no single magic "convert" button. Pick the route that matches the
input and be explicit about which route you used and what it guarantees.

## Route selection

| Input | Route | Measurement guarantee |
| --- | --- | --- |
| DXF / DWG / SVG vector drawing | **Local vector converter** (below) | Exact — source coordinates + units drive the mesh |
| Raster photo / scanned sketch | External image-to-3D (Rodin, Claude Design, blender-mcp) | Visual only — NOT dimensional; never claim engineering accuracy |
| Description / floor plan concept | Three.js scene code generation | Visual only |
| Need live scene control | Blender via MCP | Depends on source geometry |

**Never** present a raster-derived mesh as dimensionally correct. **Never**
call generated geometry "CAD truth" or engineering-validated.

## Route 1 — local vector converter (real, offline, dimensional)

Installed in this repository. It parses DXF/SVG vector entities, honours units
(`$INSUNITS` for DXF, `width`/`viewBox` for SVG), builds a solid by extrusion
or revolution, verifies the output bounding box against source dimensions, and
exports OBJ, GLB and STL.

### Via the API (with both servers running)

```bash
# backend:  cd backend && uvicorn app.main:app --port 8000
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@part.dxf" \
  -F "operation=extrude" \
  -F "depth_mm=20" \
  -F "name=Flange"
# -> ConversionResult JSON with output_bbox_mm, measurement_error_mm,
#    watertight, and downloads.{obj,glb,stl}

curl -OJ http://localhost:8000/api/v1/conversion/CNV-XXXXXXXX/download/glb
```

### Via Python

```python
from app.convert.converter import convert_file
result = convert_file("part.dxf", operation="extrude", depth_mm=20)
print(result["output_bbox_mm"], result["measurement_error_mm"])
```

### Via the CLI script

```bash
python scripts/convert_2d_to_3d.py part.dxf --depth 20 --out out/
python scripts/convert_2d_to_3d.py drawing.svg --operation revolve --depth 30
```

### Verify measurements (mandatory)

The result must include `output_bbox_mm`. For a 100 × 60 mm rectangle extruded
20 mm, assert `[100, 60, 20]` within 0.01 mm. If `measurement_error_mm` is
above 0.1 mm, report it and do not claim correctness. Closed profiles only;
open polylines and raster files must be rejected with a clear message.

## Route 2 — Blender via MCP (optional, not configured)

Requires a Blender installation and a `blender-mcp` bridge. When configured,
drive Blender with Python to import a DXF/SVG, build the mesh, apply materials
(e.g. Poly Haven), and export GLB/OBJ. In this repository the adapter is
reported by `GET /api/v1/conversion/capabilities` as `not_configured`. Do not
claim it is connected. If asked to set it up: install Blender, install the MCP
bridge, then register the MCP server in OpenCode config, and verify with a
minimal scene + export before claiming success.

## Route 3 — Rodin / Claude Design image-to-3D (optional, external)

Requires API credentials and network access. Produces visually plausible
meshes from photos or prompts. **No dimensional fidelity.** Use only for
visualisation. Mark output clearly as illustrative and never cite it as
engineering geometry. In this repository these appear as `not_configured`
providers in `/capabilities`.

## Route 4 — Three.js scene code generation

For conceptual 2D→3D (floor plans, diagrams, descriptions), write procedural
Three.js / React Three Fiber code. This repository's `PumpScene.tsx` is an
example. Such geometry is illustrative; say so on screen.

## Guardrails

- Only vector input is metrically convertible locally; raster needs an external
  service and is inherently approximate.
- Dimensions come from the drawing. If the drawing has no units, ask the user
  or pass `--unit` / `unit_override`; never guess silently.
- Exports are real files — verify by loading them back (trimesh round-trip).
- Engineering review is still required before any model is trusted for
  manufacturing; see `docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md`.
