# Dataset batch conversion — raster drawings to measured 3D

This covers folders of 2D drawings in mixed raster formats: `.webp`, `.png`,
`.jpg`, `.jpeg`, `.bmp`, `.tif`, `.tiff`.

## The rule that keeps measurements correct

A raster image has no scale. **Pixels cannot prove millimetres.** Every image
in the dataset must supply its dimensions in one of two ways:

1. **Manual sidecar spec** (default, fully local and verifiable): a JSON file
   named after the image, e.g. `plate.json` beside `plate.webp`.
2. **Google Gemini vision** (optional): set `GOOGLE_API_KEY` (or
   `GEMINI_API_KEY`) and use `--source google`. The model reads the dimension
   annotations and returns a validated spec. Without a key the adapter reports
   `not configured` and the run stops rather than guessing.

If neither source provides dimensions, the image is reported as
`needs_dimensions` and **no model is produced** for it.

## Run

```sh
python scripts/batch_convert.py drawings/ models/ --source manual --spec-dir specs/

# with Google vision
GOOGLE_API_KEY=... python scripts/batch_convert.py drawings/ models/ --source google
```

Use the backend venv Python. The CLI prints a summary and writes:

- `models/report.json` and `models/report.csv`
- `models/<name>/<name>.obj`, `.glb`, `.stl` and `result.json`
- `models/_dxf/<name>.dxf` and its `.expected.json` sidecar

## Spec format

```json
{
  "units": "mm",
  "name": "plate",
  "outer": {"shape": "rectangle", "width": 100, "height": 60},
  "holes": [{"x": 25, "y": 30, "diameter": 10}],
  "depth_mm": 8,
  "operation": "extrude"
}
```

Other outer shapes: `circle` (`diameter`, optional `center`), `polygon`
(`points`), `profile` (`points`, x = radius, y = axial, for revolve). Units may
be `mm`, `cm`, `m`, `in` or `ft`. The authored DXF contains both the geometry
and real DIMENSION entities, so `measurement_error_mm` is a genuine check.

## Verification per image

A row is `converted` only when all three hold:

- output bbox matches the authored expected bbox within **0.05 mm**;
- `watertight` is `true`;
- `measurement_error_mm` is `0.0` or `null`.

Anything else is `mismatch` and is reported, never silently accepted.

## Observed run

A mixed set of four images (`.webp`, `.png`, `.jpg`, `.jpg`) produced:

```
images: 4, converted: 3, mismatches: 0, needs_dimensions: 1, failed: 0
plate.webp  [100,60,8]   err 0.0  watertight
flange.jpg  [140,140,12] err 0.0  watertight
shaft.png   [40,40,30]   watertight
unknown.jpg needs_dimensions: no manual spec found for this drawing
```

Three regression tests cover the mixed-format batch, the missing-key behaviour
of the Google adapter, and spec validation.

## Honest limits

- Google vision was **not live-tested** here (no key). The adapter follows the
  Gemini `generateContent` REST contract and is reported as unconfigured
  without a key; do not treat it as verified until you run it with your key and
  inspect the report.
- Vision-extracted dimensions should be spot-checked: a model can misread a
  blotted annotation. The bbox and `measurement_error_mm` checks catch arithmetic
  mistakes, not a wrong number read from the image.
- A correct mesh is still not an approved engineering model.
