# Turning a PICTURE of a 2D diagram into a measured 3D model

This is the most important distinction in the whole skill.

- A **vector drawing** (DXF/SVG) contains exact coordinates and units → convert directly.
- A **picture** (PNG/JPG/photo/screenshot) is a raster. It contains pixels, not
  measurements. **A picture with no dimension annotation and no known scale
  cannot produce a dimensionally correct 3D model.** No tool can infer absolute
  millimetres from an unscaled photograph. Do not guess.

## Decision tree

```
Input picture?
├── Has dimension text (e.g. "100", "Ø10", "PCD160") or a scale bar?
│   └── YES → read the numbers, author a measured DXF, convert, verify (below)
└── NO
    └── Ask the user for overall size and depth (and hole sizes if present).
        Until then: no metric conversion. Optional visual-only image-to-3D is
        external and not configured — do not present it as measured.
```

## Workflow for a picture WITH dimensions

1. **Read the annotations.** You can see the image. Record every dimension you
   can read: overall width/height or diameter, hole diameters and positions,
   depth/thickness, units (mm/inch), and whether the shape is a plate, flange,
   bracket or revolve profile.
2. **Write a JSON spec** using the numbers exactly as read. Example:

   ```json
   {
     "units": "mm",
     "name": "Flange",
     "outer": {"shape": "circle", "diameter": 140, "center": [0, 0]},
     "holes": [
       {"x": 40, "y": 0, "diameter": 12},
       {"x": -40, "y": 0, "diameter": 12}
     ],
     "depth_mm": 12,
     "operation": "extrude"
   }
   ```

   Supported outer shapes: `rectangle` (`width`,`height`), `circle`
   (`diameter`, optional `center`), `polygon` (`points`), and `profile`
   (`points`, for revolve where x = radius and y = axial distance).
3. **Author the measured DXF** (it writes geometry *and* DIMENSION entities):

   ```sh
   ./scripts/author.sh spec.json flange.dxf
   ```

   It also writes `flange.expected.json` with the expected bbox.
4. **Convert and verify** against that expectation:

   ```sh
   ./scripts/convert.sh flange.dxf --depth 12 --out models/ > result.json
   ```

   Compare `output_bbox_mm` from `result.json` with `expected_bbox_mm` from
   `flange.expected.json`. They must match within 0.01 mm, and
   `measurement_error_mm` must be `0.0`. If not, stop and report the mismatch.
5. **Optionally render a PNG** for a visual artifact:

   ```sh
   ./scripts/preview.sh models/flange.glb models/flange.png --result result.json
   ```

## Many pictures at once

For a dataset of raster drawings use the batch pipeline instead of handling
each image by hand:

```sh
python ../../../scripts/batch_convert.py drawings/ models/ --source manual --spec-dir specs/
```

It accepts `.webp/.png/.jpg/.jpeg/.bmp/.tif`, writes OBJ/GLB/STL plus a report,
and marks any image without dimensions as `needs_dimensions`. With
`GOOGLE_API_KEY` set, `--source google` asks Gemini to read the annotations;
that adapter is optional and must be verified with your own key. See
`docs/DATASET_BATCH.md` at the project root.

## Canvas / browser

Agents have **no native canvas**. Use whichever applies:

- **Headless (default):** the CLI + PNG renderer above need no browser at all.
- **Interactive browser:** only if a visual check is requested. Open
  `http://localhost:5173/cad-converter` in a browser tab, upload the authored
  DXF, convert, and read the rendered metrics. OpenCode's file preview shows
  images/files, not a live orbit/zoom 3D surface.

## Honesty rules

- Never invent a dimension to fill a gap. Ask the user.
- If the picture has only *some* dimensions, model only what is determined and
  state which dimensions were assumed or are missing.
- External image-to-3D (Rodin / Claude Design / blender-mcp) is visual only and
  reported `not_configured`; it cannot satisfy "no error in measurements".
- A result faithful to annotated dimensions still needs engineering review.
