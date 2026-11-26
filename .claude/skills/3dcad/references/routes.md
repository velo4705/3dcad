# Other 2D → 3D routes

This skill is headless-first. These routes exist for cases where a vector
drawing is not available or a richer visual result is wanted. Be explicit about
which route was used and what it guarantees.

## 1. Local vector converter (recommended)

Already described in `SKILL.md`. Offline, deterministic, dimensionally correct.
No browser, no credentials, no external service.

## 2. Blender via MCP — optional, not configured

Requires a Blender installation and a `blender-mcp` bridge registered with
OpenCode. When configured, an agent can drive Blender Python live to import a
drawing, build/extrude it, apply materials and export GLB/OBJ.

- Setup: install Blender, install the MCP bridge, register the MCP server, then
  verify with a minimal scene + export before claiming it works.
- In this project it appears as `blender_mcp: not_configured`.
- Dimensional fidelity only if the source geometry itself is dimensional.

## 3. Rodin / Claude Design image-to-3D — optional, external

Photo or prompt → visually plausible OBJ/GLB. Requires credentials and network.
**No dimensional fidelity.** Label output as illustrative; never cite it as
engineering geometry. Both appear as `not_configured` in `/capabilities`.

## 4. Three.js scene code — illustrative

Write procedural Three.js / React Three Fiber code from a description or
diagram. `frontend/src/components/three/PumpScene.tsx` is an example. Useful
for concepts, not measurements.

## Visual output without a browser

Agents have no native canvas. To produce a visual artifact while staying
headless:

1. Convert the drawing to GLB with the CLI, keeping the JSON result:

   ```sh
   ./scripts/convert.sh part.dxf --depth 20 --out models/ > result.json
   ```

2. Render a PNG with the bundled software rasterizer (no browser/GPU/display):

   ```sh
   ./scripts/preview.sh models/part.glb models/part.png --result result.json
   ```

   Optional: `--width`, `--height`, `--azimuth`, `--elevation`, `--max-faces`.

   The renderer uses a z-buffer and Lambert shading, and captions the image
   with the measured bbox. `--max-faces` is a *best-effort* target: when the
   optional `fast-simplification` backend can reduce the mesh it does so;
   topology-preserving meshes may stay above the target. The result is always
   coherent — face stride-sampling is never used.

3. Save the PNG beside the model and present it as a file. OpenCode can show it
   in the Review pane with `browser.preview`.

OpenCode can preview image/HTML files in its Review pane (`browser.preview`),
but that is a **file viewer**, not a live orbit/zoom 3D surface. Interactive
rotation/zoom requires opening the project's Vite app in a real browser tab.

## Guardrails for every route

- Raster-derived geometry is never dimensional.
- No machine control, PLC writes or real enterprise connections.
- Label synthetic and illustrative output honestly.
- Engineering review is required before any model is trusted for manufacturing.
