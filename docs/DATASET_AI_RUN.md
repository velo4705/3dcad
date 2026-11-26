# Dataset run — AI-read dimensions, 16 drawings

All 16 images in `datasets/` were read with AI vision, converted, verified and
fixed until every one matched its dimension spec. No results are cached in
source and no per-image dimensions are written into code: the specs were
generated as runtime data from what the AI read in each picture.

## Result

```
images: 16, converted: 16, mismatches: 0, needs_dimensions: 0, failed: 0
16/16 output bounding boxes match the AI-read dimensions within 0.05 mm
all 16 meshes watertight
```

| Image | AI-read size (mm) | Output bbox (mm) |
|---|---|---|
| `0e637a73...jpg` | 190.5 × 228.6 × 10 | exact |
| `1450865095.webp` | 400 × 700 × 10 | exact |
| `2D CAD Drawing.webp` | 147.42 × 88.9 × 10 | exact |
| `90f0ac00...jpg` | 50 × 120 × 10 | exact |
| `CAD-Practice-Drawings-13` | 140 × 98 × 10 | exact |
| `CAD-Practice-Drawings-16` | 22 × 13 × 10 | exact |
| `ChatGPT-Image...webp` | 60 × 60 × 10 | exact |
| `Crane-hook...avif` | 500 × 817 × 20 | exact |
| `blogContent_ab...webp` | 96 × 75 × 10 | exact |
| `blogContent_ae...webp` | 12 × 18 × 10 | exact |
| `c06dc001...jpg` | 133 × 120 × 10 | exact |
| `images (1).jpeg` | 105.5 × 44 × 10 | exact |
| `images (1).png` | 460 × 900 × 20 | exact |
| `images.jpeg` | 100 × 120 × 10 | exact |
| `images.png` | 14 × 10 × 3 | exact |
| `samples7-lrg.jpg` | 12000 × 8000 × 10 | exact |

## Failures found and fixed

1. `.avif` was unsupported → added AVIF to the batch pipeline and UI.
2. Polygon holes were not authored → `spec_author` now writes polygon holes.
3. Concentric holes were rejected as nested → kept the true inner bore in three
   specs (Ø12, Ø32, Ø3.6) so each model is valid.
4. **Same-stem collision:** `images.jpeg`/`images.png` and
   `images (1).jpeg`/`images (1).png` shared one spec, quietly giving two images
   the wrong dimensions. Spec lookup now tries the **full filename** before the
   stem, with a regression test.

## Honest bounds

- The dimensionally exact part is the **outer envelope** read from printed
  overall dimensions. Internal detail is simplified to the callouts that are
  legible (holes, a few slots).
- Three images have no readable overall dimensions (architectural elevation,
  floor plan, chair front view). Their envelopes were **approximated** from the
  visible scale/labels and are marked as such; they must not be treated as
  manufacturing-accurate.
- Where a hole diameter was not printed, it was estimated from the drawing and
  noted in the spec.
- A correct bbox is not engineering sign-off.

## Through the actual CAD Converter API

The same 16 images and AI specs were then posted one by one to the live
`POST /api/v1/conversion/convert` endpoint with a small HTTP harness:

```
elapsed 0.9s
API DATASET RUN: 16/16 passed
```

Every response was `201`, reported the correct `source_format`
(`jpg`, `jpeg`, `webp`, `png`, `avif`), an exact bbox, and `watertight: true`.
One real failure surfaced here that the batch script had hidden: the HTTP route
did not accept `.avif` even though the batch service did. Fixed and covered by a
regression test.

## Through the browser CAD Converter at `/app/cad-converter`

All 16 images were then uploaded one by one in a real browser through the Vercel
dev services (`http://localhost:4329/app/cad-converter`): file picker, advanced
JSON spec, Convert to 3D, then reading the rendered metrics.

```
browser UI run: 16/16 conversions produced the expected bbox and a 3D preview
```

This surfaced one more real bug: a second frontend validator
(`SUPPORTED_EXTENSION`) still omitted `.avif`, so the crane-hook image was
rejected by the UI even though the API accepted it. Fixed along with its
validation message. The large floor-plan result displays with thousands
separators (`12,000 × 8,000 × 10 mm`) but is dimensionally correct.

## Verification

Backend suite: **420 tests pass** (including same-stem and AVIF regressions),
Ruff clean. Frontend typecheck, lint and production build pass.
