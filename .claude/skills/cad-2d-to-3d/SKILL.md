---
name: CAD 2D-to-3D Converter
description: Convert 2D CAD drawings (DXF/SVG) into dimensionally-correct 3D meshes (OBJ/GLB/STL). Use when asked to turn a 2D diagram, part drawing, floor plan, schematic or SVG into a 3D model, or to verify that generated geometry matches drawing dimensions. Headless by default; browser preview is optional.
---

# CAD 2D → 3D Converter

**Agents have no native visual canvas.** Conversion is headless — shell, files
and code. The Three.js `<canvas>` in this project lives in a browser; it is only
reachable through browser tools, and only when a visual check is wanted.

## Choose the route

| Input | Route | Dimensional guarantee |
| --- | --- | --- |
| DXF / SVG vector drawing | Local converter (default) | Exact — source coordinates + units drive the mesh |
| Raster photo / scanned sketch | External image-to-3D | None — visual only, never claim measurements |
| Description / floor-plan concept | Three.js scene code | None — illustrative |

**Never** present a raster-derived mesh as dimensionally correct. **Never** call
generated geometry "CAD truth" or engineering-validated.

## Default workflow — headless

1. **Locate the converter.** From this skill's directory, the project root is
   `../../..`. The CLI is `scripts/convert_2d_to_3d.py`. A wrapper that resolves
   this for you is `scripts/convert.sh`.
2. **Run it**, supplying the drawing, operation and depth in millimetres:

   ```sh
   ./scripts/convert.sh part.dxf --depth 20 --operation extrude --out models/
   ```

   Equivalent direct call:

   ```sh
   python ../../../scripts/convert_2d_to_3d.py part.dxf --depth 20 --out models/
   ```

3. **Read the JSON result** printed to stdout. Required fields:
   `output_bbox_mm`, `source_dimensions_mm`, `measurement_error_mm`,
   `watertight`, `volume_mm3`, `face_count`, `vertex_count`, `warnings`, and
   `downloads.{obj,glb,stl}`.
4. **Verify** (see `references/verification.md`):
   - output bbox matches the drawing's intended dimensions within **0.01 mm**
     for DXF and **0.05 mm** for SVG;
   - `watertight` is `true`;
   - `measurement_error_mm` is `0.0` or `null` — if it is large, report it;
   - re-load at least one exported file and confirm its bbox matches.
5. **Deliver** the OBJ/GLB/STL files and the measured dimensions. State clearly
   that the model is faithful to the *source drawing* and still needs
   engineering review.

## Alternative — REST API

Use when a backend is already running (`uvicorn app.main:app --port 8000`).
Exact contract and curl examples: `references/api.md`.

```sh
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@part.dxf" -F "operation=extrude" -F "depth_mm=20"
```

## Optional — interactive browser preview

Only do this if a visual check is explicitly wanted. Agents do not "have" a
canvas; they drive one through browser tools.

1. Start the backend (`uvicorn app.main:app --port 8000`) and frontend
   (`npm run dev` in `frontend/`).
2. Open `http://localhost:5173/cad-converter` in a browser tab.
3. Upload the drawing, choose Extrude/Revolve and depth, convert.
4. Read the rendered metrics and use a screenshot if a visual artifact helps.

Note: OpenCode's file preview shows images/HTML files, **not** a live orbit/zoom
3D surface. Live 3D requires the actual browser tab running the app.

## Visual output without a browser (preferred for agents)

Render a shaded PNG directly from the exported mesh — no browser, GPU or
display needed:

```sh
./scripts/convert.sh part.dxf --depth 20 --out models/ > result.json
./scripts/preview.sh models/part.glb models/part.png --result result.json
```

`scripts/render_preview.py` is a pure NumPy/Pillow software rasterizer with a
z-buffer and Lambert shading. It caps very large meshes at 60,000 faces so
previews stay fast. The PNG carries a caption with the model name and measured
bbox. Present it as a file; remember it is an illustration, not a measurement.

## Optional external routes

Blender via MCP, Rodin image-to-3D and Claude Design are documented in
`references/routes.md`. They are reported as `not_configured` by
`GET /api/v1/conversion/capabilities` and are visualisation-only. Do not claim
they are connected.

## Guardrails

- Only DXF/SVG are metrically convertible locally; raster input is rejected.
- Dimensions come from the drawing. If units are absent, ask or pass
  `--unit`; never guess silently.
- Never fabricate citations, test results, dimensions or integrations.
- Never connect to or control machines, PLCs or safety systems.
- A dimensionally correct mesh is not an approved engineering model.

## Files in this skill

- `scripts/convert.sh` — headless CLI wrapper
- `scripts/preview.sh` / `scripts/render_preview.py` — browser-free PNG renderer
- `references/api.md` — REST contract and curl examples
- `references/verification.md` — dimensional checks, troubleshooting, bounds
- `references/routes.md` — external 2D→3D routes and preview options
