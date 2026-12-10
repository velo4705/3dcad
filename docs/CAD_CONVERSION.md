# 2D → 3D CAD Conversion

This project includes a **real, local, dimensionally-correct** vector-to-solid
converter. It is not a simulation and not a rendered illusion: it reads the
coordinates and units from a 2D vector drawing, constructs a B-rep solid, and
writes actual mesh files.

> Scope: **vector drawings only** — DXF and SVG. Raster photos are not traced
> locally; external image-to-3D services are optional and never claim
> dimensional accuracy.

---

## Why vector-first

The input that carries trustworthy measurements is a vector CAD drawing, not a
photograph. A DXF file has exact entity coordinates plus a `$INSUNITS` header;
an SVG has a `viewBox` and a physical `width` with units. Those are ground
truth. Raster tracing would have to *guess* scale and edges, so this converter
deliberately refuses raster input rather than produce a plausible-looking but
wrong model.

---

## What it does

1. **Parse** — DXF: `LWPOLYLINE`, `POLYLINE`, `CIRCLE`, `ARC`, chained `LINE`
   entities; SVG: paths and basic shapes via `svg.path`, flattened with a high sample count.
2. **Scale to millimetres** — DXF `$INSUNITS` (inch, feet, mm, cm, m, yards,
   mils …) or an explicit `unit_override`; SVG `width`/`viewBox` with `mm`,
   `cm`, `in`, `pt`, `px` (96 dpi).
3. **Build** — select the largest closed profile as the outer shell, other
   closed profiles as holes; build with `shapely.Polygon`, then extrude or
   revolve with `trimesh` (manifold triangulation engine).
4. **Verify** — compare the generated mesh bounding box with the source 2D
   dimensions, and with any DXF `DIMENSION` measurements; report
   `measurement_error_mm`.
5. **Export** — real `.obj`, `.glb` and `.stl` files under
   `backend/data/conversions/{id}/`.

Result: an actual solid with a measurable bounding box, volume, face count and
watertightness flag — not a decorative mesh.

---

## API

Base: `http://localhost:8000/api/v1/conversion`

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/convert` | multipart upload → `ConversionResult` |
| GET | `/jobs` | previous conversions |
| GET | `/{id}` | one result |
| GET | `/{id}/download/{obj\|glb\|stl}` | download generated file |
| GET | `/capabilities` | local converter + optional providers state |

Example:

```bash
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@flange.dxf" \
  -F "operation=extrude" \
  -F "depth_mm=12" \
  -F "name=Flange"
```

`ConversionResult` includes `output_bbox_mm`, `source_dimensions_mm`,
`declared_dimensions_mm`, `measurement_error_mm`, `watertight`, `volume_mm3`,
`vertex_count`, `face_count`, `warnings`, and `downloads.{obj,glb,stl}`.

The UI exposes this at **`/cad-converter`** with a live GLB preview and
download buttons.

---

## Dimensional verification

The method was validated with a bounded 7-case matrix before implementation
(see the results in `docs/VERIFICATION.md`). The cases and the guarantee they
prove:

| Case | Input | Expected bbox (mm) | Result |
| --- | --- | --- | --- |
| Trivial | 10 × 10 rectangle, depth 5 | 10 × 10 × 5 | exact |
| Typical | Ø140 flange, 4 × Ø12 holes, depth 12 | 140 × 140 × 12 | exact, watertight |
| Boundary (units) | 2 × 3 inches drawing | 50.8 × 76.2 × 6.35 | exact after ×25.4 |
| Adversarial | open polyline | clear rejection | rejected, no mesh |
| SVG | viewBox 200 × 100, `width="200mm"` | 200 × 100 × 7 | exact |
| Revolution | annular profile | 40 × 40 × 30 | exact |
| Impossible | raster `.png` | clear rejection | rejected, no mesh |

Tolerance used: 0.01 mm for DXF, 0.05 mm for SVG (curve sampling).

Two honest notes from the implementation:

- `unit_override` applies to DXF only. For SVG, scale comes from `viewBox` plus
  physical `width`/`height`; supplying an override adds an explicit warning
  rather than silently changing the result.
- Revolved solids report `watertight: false` (a limitation of trimesh's
  revolve output). Their extents are still exact — the flag is reported
  truthfully rather than concealed.

### Observed bounds of the method

Proven for: closed polylines and circles, simple holes, explicit DXF units,
SVG with physical width, straight extrusion and revolution, OBJ/GLB/STL export
with round-trip dimension checks, and graceful rejection of open profiles and
raster files.

**Not proven** (do not assume): DWG (DXF only), spline/ellipse-heavy drawings,
self-intersecting or nested outlines beyond simple shell+holes, GD&T tolerance
semantics, multi-body assemblies, drawing-scale-vs-model-scale mismatches, and
very large drawings. Those need engineering review or a real CAD kernel.

---

## Other routes (from the wider 2D→3D tooling landscape)

The local converter is the only route that is both offline and dimensional.
The others are documented honestly and are reported as `not_configured` by
`/capabilities` unless actually set up:

- **Blender via MCP** — drive Blender Python live to import/build/export; needs
  Blender + an MCP bridge. Dimensional fidelity only if the source geometry is.
- **Rodin / external image-to-3D** — photos → visual meshes; no measurements.
- **Claude Design / design-to-3D** — prompts or images → OBJ/GLB for visual
  use; no engineering accuracy.
- **Three.js scene code** — procedural interactive scenes (see `PumpScene.tsx`);
  illustrative by definition.

The repo ships an OpenCode/Claude Code skill at
`.opencode/skills/3dsculpt/SKILL.md` (mirrored in `.claude/skills/3dsculpt`) that
teaches an agent which route to choose, how to turn a dimensioned picture into
a measured DXF, and how to verify the result.

---

## Stateless generate-and-download

No database is needed to convert a drawing. `POST /convert/download` returns one
ZIP with `result.json` and the OBJ/GLB/STL files in the same response and keeps
no job history. Use it when all you want is generation and downloading. The
normal `/convert` endpoint persists metadata so the result appears in
"Recent conversions" and can be re-downloaded later.

## Z-axis slider

The CAD Converter form has a thickness/depth slider that controls the Z axis of
the generated board. It is synchronised with an exact numeric field. For vector
drawings the slider sets extrusion depth; for raster uploads it sets the spec's
`depth_mm`. Revolve ignores depth because its Z axis comes from the profile.
Verified: slider 55.5 mm produced result bbox `[100,60,55.5]` and a reloaded GLB
with extents `[100,60,55.5]`, watertight. After conversion, moving the slider
rescales the live Three.js preview and download URLs include `?depth_mm=...`;
the backend rescales the stored mesh on Z without any AI or re-conversion, and
the original job stays unchanged (regression test `test_scaled_download.py`).

## Direct raster upload (PNG, JPG, WEBP, ...)

`POST /convert` and `POST /convert/download` now also accept `.png`, `.jpg`,
`.jpeg`, `.webp`, `.bmp`, `.tif` and `.tiff`. A raster has no intrinsic scale, so
there are three honest ways to supply one:

1. `trace=true` plus `width_mm` and `height_mm` read from the printed drawing.
   The raster tracer extracts the real enclosed outline and scales it to those
   dimensions. This is the measured mode.
2. `trace=true` plus `auto_scale=true`. No dimensions are required; the image
   width/height in pixels are used as millimetres. The outline is traced from
   the drawing, but the physical size is approximate. The result carries an
   explicit warning: *"Approximate scale: 1 image pixel = 1 mm. Dimensions are
   not measured from the drawing."*
3. A `spec` form field: a JSON object with the dimensions read from the
   drawing. The backend authors a measured DXF from that spec. Without any of
   the above the request is rejected with a clear error.

The CAD Converter page previews the uploaded image beside the generated 3D
model. Tracing is enabled by default for raster uploads and the "no dimensions
needed" option is the default; uncheck it to enter measured millimetres. The
advanced JSON spec remains available. Vector files ignore all raster fields.

### Async conversion

The UI calls `POST /api/v1/conversion/convert-async`, which accepts the same
multipart form as `/convert` and returns `202` with a job id and poll URL almost
immediately. `GET /api/v1/conversion/jobs/{job_id}` returns `pending`,
`running`, `completed` (with the same `ConversionResult` as the sync endpoint)
or `failed` (with an error string). This keeps long Gemini Vision chains from
hitting Vercel's 60 s function timeout. The original `/convert` endpoint remains
synchronous for local tests and API compatibility.

Job state is written to `data/conversions/{id}/job.json`. On Vercel, `/tmp` is
ephemeral and not shared between function instances, so a daemon-thread worker
cannot be polled across invocations. When `VERCEL` is set, `convert-async`
therefore runs the bounded conversion inline and returns the completed result
in the same `202` response (`result` field); the frontend skips polling in that
case. For a production queue, replace this with a durable store/worker.

Verified locally with the hook drawing: `trace=true&auto_scale=true&depth_mm=10`
returned `201`, output bbox `[235.0,279.0,10.0]`, watertight, with inline
OBJ/GLB/STL and the approximate-scale warning. Measured mode with width `50` and
height `120` returned bbox `[50.0,120.0,10.0]`. 424 backend tests pass.

Raster tracing deliberately uses only Pillow, NumPy and Shapely. OpenCV was
removed because its wheel pushed the Vercel function bundle over the 500 MB
Lambda limit; the tracer implements thresholding, flood fill, connected
components and Moore-neighbour contour tracing directly instead.

The converter also accepts `erase_boxes`: a JSON list of `[x, y, width, height]`
percent rectangles that are whitened before thresholding. Use this to remove
measurement text and leader lines that would otherwise be traced as geometry.
This is the most effective LDT improvement for drawings whose annotations touch
the part outline.

`POST /api/v1/conversion/trace` returns the raw LDT outer/hole polygons before
any mesh is built. The CAD Converter can overlay them on the source image; click
an orange vertex or a red hole to remove it, then convert. The cleaned outline
is submitted as an explicit polygon `spec`, so no mesh is built from the
unwanted geometry.

The converter accepts optional `crop_x`, `crop_y`, `crop_w` and `crop_h` form
fields (percent of the image). When supplied, LDT traces only that region, so
title blocks and dimension text outside the part are ignored. Supply all four
or none; the box must stay inside the image.

When AI mode is enabled (`vision=true`), Gemini Vision is the primary path and
produces the material mask before any pixel tracer. LDT is used only if Gemini
fails. The warning says which path produced the result.

### Enhanced local tracer (handwritten and detailed drawings)

`app/convert/tracer_v2.py` adds three upgrades to LDT:

1. **Adaptive thresholding** using integral images removes ruled-paper lines,
   gradients and uneven photo lighting without discarding faint pencil strokes.
2. **Detail-preserving thresholds** keep tiny enclosed regions and small holes
   instead of merging or discarding them.
3. **Self-verification**: the traced polygon is rasterised back into an image,
   compared with the extracted material mask by IoU, and the best of three
   preprocessing variants is kept. This is deterministic inference-time
   feedback — it is **not** ML training.

Async jobs expose `progress`, `stage` and `message` while tracing runs; the UI
shows a progress bar.

**Honest limits:** the enhanced tracer still produces a single extruded
silhouette. It cannot reconstruct hidden 3D volume from one view. True
multi-view 3D reconstruction and learned shape recognition need a GPU worker or
training data, neither of which is available in this POC.

Gemini Vision now returns a 48×48 **material mask** rather than raw polygon
coordinates. The model marks solid material and enclosed holes; the local
contour code converts that mask into the polygon spec. This keeps the AI
responsible for semantic shape understanding while the geometry stays
deterministic.

An optional **Gemini Vision** path (`vision=true`) sends the image to
`gemini-3.8-flash` via REST using `httpx` and asks it for a normalised polygon
spec, which the local converter then extrudes. It requires `GEMINI_API_KEY` on
the backend; without it the endpoint returns `503` with a clear message rather
than a generic 500. This adds no heavy dependency and keeps the Vercel bundle
small. The result is flagged as model-interpreted and must be verified against
the drawing.

## Raster drawing datasets

Folders of `.webp/.png/.jpg` drawings are handled by the batch pipeline in
[DATASET_BATCH.md](DATASET_BATCH.md). The rule is the same: dimensions must be
supplied by a sidecar spec or read by optional Google Gemini vision. Images
without dimensions are reported, never guessed.

## Full test campaign

A large campaign covering 22 authored measured drawings and 10 real downloaded
samples — with expected vs observed dimensions, bugs found and fixed, and
proven bounds — is recorded in [CAD_TEST_CAMPAIGN.md](CAD_TEST_CAMPAIGN.md).

## Still required for manufacturing use

A correct bounding box does not make a part manufacturable. See
`docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md`: authoritative CAD/PLM
ingestion, feature recognition, revision control, tolerance/GD&T validation,
and sign-off by a responsible engineer remain productionization work.
