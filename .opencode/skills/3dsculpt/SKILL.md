---
name: 3dsculpt
description: Convert 2D CAD drawings, SVG files, or pictures of drawings that contain dimension annotations into dimensionally-correct 3D meshes (OBJ/GLB/STL). Use when asked to turn a 2D diagram, part drawing, floor plan, photo of a drawing, or schematic into a 3D model, or to verify that generated geometry matches drawing dimensions. Headless by default; browser preview optional.
---

# 3DSculpt — 2D → 3D conversion

**Measurements come from vector coordinates or explicit annotations — never
from pixels alone.** Agents have no native canvas: conversion is headless
(shell, files, code). The Three.js canvas in this project lives in a browser and
is only reachable through browser tools, and only when a visual check is wanted.

## Choose the route

| Input | Route | Measurement guarantee |
| --- | --- | --- |
| DXF / SVG vector drawing | Convert directly | Exact — source coordinates + units |
| Picture with dimension text or scale bar | Read dimensions → author measured DXF → convert | Exact **if** the read numbers are correct |
| Picture with no dimensions | Ask the user for sizes | None until dimensions are supplied |
| Description / concept | Three.js scene code | None — illustrative |

**Never** invent a dimension. **Never** call a raster-derived mesh
dimensionally correct. **Never** call generated geometry "CAD truth".

## A. Vector drawing (DXF/SVG)

From this skill's directory the project root is `../../..`.

```sh
./scripts/convert.sh part.dxf --depth 20 --operation extrude --out models/ > result.json
```

Check `result.json`: `output_bbox_mm` must equal the drawing dimensions within
**0.01 mm** (DXF) or **0.05 mm** (SVG), `watertight` must be `true`, and
`measurement_error_mm` must be `0.0` or `null`. See
`references/verification.md`.

## B. Picture of a diagram (the common case)

1. **Read every dimension annotation in the image** — overall width/height or
   diameter, hole diameters and positions, thickness/depth, and units.
2. If there are **no** dimensions or scale bar, stop and ask the user. See
   `references/picture-input.md` — an unscaled picture cannot yield millimetres.
3. Write a JSON spec from the numbers you read and author a measured drawing:

   ```sh
   ./scripts/author.sh spec.json part.dxf
   ```

   This writes geometry **and** real DIMENSION entities, plus
   `part.expected.json` with the expected bounding box.
4. Convert with `convert.sh` and compare `output_bbox_mm` against
   `part.expected.json`. They must agree within 0.01 mm and
   `measurement_error_mm` must be `0.0`. If not, stop and report it.

Full spec format and decision tree: `references/picture-input.md`.

## C. REST API (optional)

Only when a backend is already running on port 8000; see `references/api.md`.

```sh
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@part.dxf" -F "operation=extrude" -F "depth_mm=20"
```

## D. Visual output

Agents have no canvas. Two options:

- **Headless PNG (preferred):**

  ```sh
  ./scripts/preview.sh models/part.glb models/part.png --result result.json
  ```

  Pure NumPy/Pillow z-buffer renderer — no browser, GPU or display.
- **Interactive browser (only if asked):** start the backend and frontend, open
  `http://localhost:5173/cad-converter` in a browser tab, upload, convert, read
  the metrics. OpenCode's file preview shows files, not a live 3D surface.

## Guardrails

- Only vector files or pictures with readable dimensions are metrically usable.
- Dimensions come from the drawing/annotations; if units are absent, ask or pass
  `--unit`. Never guess silently.
- Never fabricate dimensions, citations, test results or integrations.
- No machine/PLC control. External routes (Blender MCP, Rodin, Claude Design)
  are optional, visual-only and reported `not_configured`.
- A correct mesh still needs engineering review before manufacturing use.

## Files in this skill

- `scripts/author.sh` / `author_dxf.py` — turn read dimensions into a measured DXF
- `scripts/convert.sh`, `preview.sh`, `render_preview.py` — convert + PNG preview
- `references/picture-input.md` — picture decision tree and spec format
- `references/verification.md` — dimensional checks, bounds, troubleshooting
- `references/api.md` — REST contract
- `references/routes.md` — external routes and preview options
