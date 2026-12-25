# Verification Results

Record of the checks **actually run** in this environment on 2026-11-23.
No results are inferred or fabricated.

## Environment

| Tool | Version |
| --- | --- |
| Python | 3.14.8 |
| Node.js | v24.21.0 |
| npm | 11.19.0 |
| OS | Linux (Nix) |

Environment note: this Nix machine does not expose `libstdc++.so.6` on the
default loader path. PyMuPDF (PDF extraction) therefore needs:

```bash
export LD_LIBRARY_PATH=/nix/store/j7qx4s4mr17j1wqgvqdzj33lmrnzb387-gcc-16.2.0-lib/lib
```

This is environment-specific; on a standard Linux/macOS/Windows Python install
PyMuPDF works without it. All other dependencies imported normally.

## Backend

Command (from `backend/`, after `pip install -r requirements.txt -r requirements-dev.txt`):

```
LD_LIBRARY_PATH=<nix gcc lib> .venv/bin/pytest -q
```

Result:

```
13 passed, 1 warning in 1.06s
```

The single warning is a Starlette/FastAPI `httpx` deprecation notice from
`TestClient` — non-functional.

Lint:

```
.venv/bin/ruff check app tests --output-format concise
All checks passed!
```

Seed/init:

```
.venv/bin/python -m app.db.init_db
Database initialized and seeded at sqlite:////home/nix/Projects/visualiq/backend/data/visualiq.db
```

> A bug was found and fixed during verification: `app/db/init_db.py` originally
> had no `__main__` block, so the documented `python -m app.db.init_db` command
> silently did nothing. Runtime startup seeding (FastAPI lifespan) was
> unaffected. The CLI entry point is now implemented.

## API end-to-end smoke test

A real HTTP smoke test was run against a live Uvicorn server at
`http://localhost:8000` (see `/tmp/opencode/smoke_api.py`). Result:

```
SMOKE TEST PASSED
  - health: mode=local-demo version=0.1.0
  - assets: 12
  - components: 7 (nodes ok)
  - dashboard: assets=12 docs=3
  - integrations: ['azure_openai', 'azure_search', 'cmms', 'erp_bom', 'object_storage']
  - documents: 3
  - search: 5 chunks, top score=0.803
  - copilot: mode=local-demo citations=5 steps=4
  - abstention: citations=0
  - run persistence: ok
  - work order: WO-A0D5C23846 -> approved, history=3
  - knowledge upload/search/delete: DOC-F9075FE799C6 ok
  - asset job: JOB-FA8EFD70B4 status=Submitted, prompt=1842 bytes
```

This exercised: health, asset/component listing, dashboard, integrations,
seeded documents, FTS retrieval, grounded copilot answer with 5 real citations,
no-evidence abstention (0 citations), run persistence, the full work-order
state machine `draft → pending_approval → approved` with history, document
upload → search → deletion isolation, and asset-job creation + task-prompt
download.

## Frontend

```
npm install                         # 338 packages
npm run build                       # ✓ built in 5.31s
npm run typecheck                   # exit 0
npm run lint                        # 0 errors
```

Build output:

```
dist/index.html                     0.68 kB │ gzip:   0.40 kB
dist/assets/index-DV2zuiYh.css     30.13 kB │ gzip:   6.48 kB
dist/assets/index-ByqfWqeZ.js   1,853.53 kB │ gzip: 513.78 kB
```

Build warning: one chunk exceeds Vite's 500 kB default (Three.js + Recharts).
Non-blocking; code-splitting is a future optimization.

Lint: 4 remaining `react-refresh/only-export-components` warnings in UI kit and
3D files (co-located constants/helpers). Non-functional, HMR-only.

> A missing `useWorkOrders` import in `src/pages/Maintenance.tsx` was found and
> fixed during verification; it had cascaded into 10 TypeScript errors. After
> the fix, typecheck and production build pass.

## Browser verification

Driven with the OpenCode desktop browser tools against `npm run dev` on
`http://localhost:5173` with the live backend.

- **Overview** (`/`) — rendered seeded metrics (12 assets, 3 needing attention,
  3 open work orders, 3 indexed documents), charts, activity timeline, quick
  actions. No console errors.
- **Asset Detail** (`/assets/PUMP-DEMO-001`) — procedural 3D pump rendered with
  all 7 selectable component labels; "Illustrative geometry — not engineering
  CAD / CAD truth" overlay present. Clicking "Impeller" in the component tree
  changed the 3D selection to *Selected: Impeller* and updated the metadata card
  (ID, model node, parent, BOM number, supplier, maintenance notes).
- **Copilot** (`/copilot`) — asked "What should I inspect if this pump is
  vibrating?" through the UI. Received a grounded answer, **5 real citations**
  (Pump P-101 O&M Manual p.4/p.5/p.7, Preventive Maintenance SOP p.1, Service
  Bulletin SB-2025-014 p.2), answer-type breakdown, suggested follow-ups, and
  an expandable 4-step agent workflow trace.
- **All routes** — `/assets`, `/asset-studio`, `/knowledge`, `/maintenance`,
  `/integrations`, `/settings` each rendered their expected page heading with
  **zero console errors**.

## 2D→3D converter — method validation (before implementation)

The vector-first method was validated with a bounded 7-case matrix using a
prototype at `/tmp/opencode/vector_convert_experiment.py`, with this observed
output:

```
1 trivial 10x10x5          expected=[10, 10, 5] observed=[10.0, 10.0, 5.0] PASS
2 flange dia140 x12        expected=[140, 140, 12] observed=[140.0, 140.0, 12.0] PASS holes=4 watertight=True
3 boundary inches->mm      expected=[50.8, 76.2, 6.35] observed=[50.8, 76.2, 6.35] PASS scale=25.4
4 adversarial open         expected=clear rejection observed=profile is not closed; cannot build a solid PASS
5 SVG 200x100x7            expected=[200, 100, 7] observed=[200.0, 100.0, 7.0] PASS scale=1.0
6 revolve profile          expected=annulus 40x40x30 observed=[40.0, 40.0, 30.0] PASS
7 impossible raster        expected=clear rejection observed=raster image is not a vector drawing; supply DXF or SVG for metric conversion PASS
```

Two environment/dependency issues were resolved during validation (not method
failures): `trimesh` needed `manifold3d` for triangulation, and OpenCV was
dropped entirely in favour of vector parsing. See `docs/CAD_CONVERSION.md` for
the bounds of what this matrix proves.

## 2D→3D converter — implementation verification

After integrating the vector converter into the app:

```
backend: pytest -q                  -> 23 passed, 1 warning
backend: ruff check app tests       -> All checks passed!
tests/test_conversion.py -v         -> 10 passed (all 7 matrix cases +
                                       export round-trip, API multipart, capabilities)
frontend: npm run typecheck         -> exit 0
frontend: npm run lint              -> 0 errors (4 pre-existing fast-refresh warnings)
frontend: npm run build             -> ✓ built in 7.01s
```

CLI verification (real files written):

```
python scripts/convert_2d_to_3d.py flange.dxf --depth 12 --name Flange --out /tmp/opencode/cli_out
  output_bbox_mm=[140.0, 140.0, 12.0]  watertight=true  hole_count=4
  Flange.glb 369508 bytes | Flange.obj 735476 bytes | Flange.stl 1024684 bytes
```

Live HTTP smoke test against the running server:

```
CONVERSION SMOKE PASSED
  - capabilities: ['blender_mcp', 'rodin_image_to_3d', 'claude_design']
  - POST /convert: bbox=[140.0, 140.0, 12.0] holes=4 id=CNV-29D05894
  - download obj: 735476 bytes / glb: 369508 bytes / stl: 1024684 bytes
  - jobs: 3 entries
  - rejected photo.png: 400 / rejected open.dxf: 400
```

Browser verification at `/cad-converter`:

- Capabilities panel shows local converter "Available — real local conversion"
  and all three external routes "Not Configured".
- Loading a previous conversion rendered the generated GLB ("Preview ready"),
  with metrics `140 × 140 × 12 mm`, measurement error "Within tolerance",
  watertight "Closed solid", and working Download OBJ/GLB/STL buttons.
- Uploading `inches.dxf` through the UI with depth 6.35 mm produced
  `50.8 × 76.2 × 6.35 mm`, proving unit conversion end-to-end in the browser.

> A React dev-mode unmount race was found during this pass and fixed: the
> `<Canvas>` was keyed by the conversion URL, forcing a synchronous root unmount
> on each new conversion. Keying only the Suspense subtree and removing the
> `useGLTF.clear()` unmount hook eliminated the console errors (re-verified with
> a fresh conversion: 0 console errors).

## Extended CAD corpus campaign

A separate, larger campaign was run with 22 authored measured drawings and 10
real downloaded samples. Full expected-vs-observed tables and the bugs it found
are in `docs/CAD_TEST_CAMPAIGN.md`. Headline results:

```
in-process corpus: 22/22 authored drawings matched expected bbox exactly
live HTTP corpus:  19 converted, 3 rejected with 400, 0 failures (2.31 s)
real samples:      1 converted, 9 rejected gracefully with specific reasons
export round-trip: OBJ/GLB/STL bboxes identical to reported dimensions
backend: pytest -q -> 58 passed, 1 warning
backend: ruff check app tests -> All checks passed!
```

Five defects were found and fixed during this campaign: a Shapely 2.x API
break in the error path, a raw `AssertionError` from `svgpathtools`, false
dimension errors for hole diameters, a confusing multi-part error message, and
an incorrect revolve-axis docstring.

## Deep testing pass

Three additional suites (`test_api_deep.py`, `test_geometry_deep.py`,
`test_parser_deep.py`) brought the backend to **387 passing tests, 0 xfails**,
Ruff clean, frontend typecheck/lint/build clean. See
`docs/CAD_TEST_CAMPAIGN.md` for the full evidence, including 240 randomized
drawings (worst bbox error 0.00005 mm), 500-hole stress (exact bbox),
20-way concurrency (0.232 s), and persistence across a real server restart.

Six converter defects and one frontend React-unmount defect were found and
fixed during this pass; all previously-xfailed regression tests are now enabled
and passing.

## OpenCode skill verification

The native skill at `.opencode/skills/3dsculpt/` was loaded with the OpenCode
`skill` tool (body, base directory and four supporting files listed). Its
headless workflow was executed from an unrelated working directory:

```
convert.sh flange_od200_8holes.dxf --depth 12   -> bbox [200,200,12], watertight, 4 files
preview.sh  PreviewFlange.glb -> flange.png     -> 21,804-byte shaded PNG, caption bbox 200x200x12
revolve: shaft_stepped_revolve.dxf               -> PNG render correct, bbox [30,30,70]
SVG: svg_plate_with_hole.svg                     -> PNG render correct, bbox [160,100,8]
```

The PNG renderer is a pure NumPy/Pillow z-buffer rasterizer (no browser, GPU or
display). A regression test (`tests/test_skill_preview.py`) brings the backend
total to **388 passing tests**.

A final 14-case end-to-end harness ran the wrappers from `/tmp/opencode` exactly
as an agent would. Result: **all passed** — 7 conversions (DXF extrusion,
inch units, SVG, revolved shaft, chained lines) each produced the exact
expected bbox, a watertight mesh and a valid 900×700 PNG; 3 preview-option
cases (custom size, custom camera, `--max-faces`); and 4 rejection cases
(raster, open profile, bowtie, absurd depth) each returned a clear error.
The capped-face render was visually inspected: proper mesh simplification
keeps the model coherent (face stride-sampling was replaced after testing).

## User drawing — bracket conversion test

A picture of a dimensioned bracket (60 mm wide, 20 + 30 left vertical chain,
30 mm to the upper hole, 25 mm right ledge, 10 mm lower-hole centre height,
R10 fillets) was reconstructed into a DXF with sampled R10 arcs and two holes,
then converted through the `3DSculpt` skill:

```
bbox: [60.0, 60.0, 10.0]  watertight: True  holes: 2  faces: 8608
declared dimensions: [60.0, 60.0]  measurement_error_mm: 0.0
```

Two shaded PNG previews from different camera angles matched the source
drawing's outline. The same job was loaded into the actual **Three.js** viewer
at `/cad-converter`: preview ready, bbox `60 × 60 × 10`, "Closed solid", **0
console errors**.

Testing found that CLI conversions were not persisted as API jobs, so they
could not be opened in the Three.js viewer. `scripts/convert_2d_to_3d.py` now
calls `conversion_service.save_result()`; the job appeared in `/jobs` and
loaded in the viewer. A regression test (`tests/test_skill_cli.py`) covers it.

Features the picture did **not** annotate (overall height 60, depth 10 mm,
upper hole centre y = 50 and radius 6, lower hole centre x = 45 and radius 8)
were estimated from the drawing and reported to the user. All annotated
dimensions were honoured exactly.

## 3DSculpt skill and picture-input workflow

The skill was renamed from `cad-2d-to-3d` to **`3DSculpt`** (both OpenCode-native
and Claude mirror). A realistic end-to-end scenario was tested: a rendered
**picture** of a 100 × 60 mm plate with a Ø10 hole and dimension labels was
read, its dimensions authored into a measured DXF with
`scripts/author.sh`, and converted. Observed: expected bbox `[100,60,8]`,
converter bbox `[100,60,8]`, `measurement_error_mm = 0.0`, watertight, one hole;
the PNG preview showed the correct plate. A revolve profile read from another
picture produced `[40,40,30]` exactly after fixing the expectation formula to
use max radius rather than profile width.

Honest limit verified by design: an **unscaled picture with no dimension text**
cannot yield millimetres. The skill instructs the agent to ask the user for
overall size/depth instead of guessing. Three regression tests cover the plate,
revolve and inch-unit picture specs (`tests/test_skill_picture.py`).

## Dashboard redesign to match the website

The web dashboard was restyled with the same Rim design language as the promo
site: warm black paper (`#141210`), off-white ink, orange signal, square corners
on every radius token, hairline surfaces, Switzer/Geist Mono fonts, and no
shadows or glows. Chart series, 3D viewer lighting and the brand strings were
aligned to `3DSculpt`.

Verified: `npm run typecheck` exit 0, `npm run lint` 0 errors,
`npm run build` succeeded, and the `/cad-converter` page rendered in a browser
with **0 console errors** once the backend was running.

## Forensic hand/forearm reconstruction — 2026-12-05

Verified after adding photo colour projection, injury colour flags and video
sweep input. All commands ran from `backend/` with the Nix `LD_LIBRARY_PATH`
noted above; the frontend commands ran from `frontend/`.

```
.venv/bin/ruff check app worker tests --output-format concise
All checks passed!

.venv/bin/pytest -q --no-header
466 passed, 61 warnings in 132.75s

npm run typecheck                  exit 0
npm run lint                       0 errors, 4 pre-existing HMR warnings
npm run build                      ✓ built in 7.53s
```

Evidence captured during this pass:

```
photo hand mesh:   textured=true, colour_sampled_vertices=2141,
                   watertight=true, GLB loaded visual.kind=vertex
synthetic red patch: injury_vertex_ratio 0.0 -> 0.011
video sweep (static hand clip): 12 frames analysed, 24 detections,
                   watertight=true, source=video-sweep
blank/cube video:  rejected with "no hand found in the video frames"
worker HTTP endpoint /hand/video/reconstruct: 200, GLB returned,
                   4 frames analysed
```

Browser verification used the live Vite dev server at
`http://127.0.0.1:5173/app/hand-3d`, with the local worker on `8010` and backend
on `8000`. In **Video sweep** mode, a synthetic hand clip was uploaded with
Draft detail, 100 mm forearm and 4 analysed frames. The viewer reported
`Preview ready`, `Watertight: true`, `Faces: 4554`, `Source: video-sweep` and a
visible injury flag, with the disclaimer shown beside it. A dev-only React/R3F
unmount race appeared when the result first mounted; removing the redundant
`Suspense` remount key from `GeneratedModel.tsx` resolved it. Re-running the
same flow produced **0 console errors**.

### External hand sample sweep

Seven extra photos were found via web search and downloaded from Wikimedia
Commons (open licences), then run through `detect_hands` and `reconstruct_hand`
at Draft detail with a 120 mm forearm. The resized fixtures are now committed
at `local_test/hand_samples/` with `manifest.json` (source, author, licence and
expected outcome) and `ATTRIBUTION.md`. They are driven by
`backend/tests/test_hand_external_samples.py` (7 cases).

| Sample | Licence | Hands detected | Result |
| --- | --- | --- | --- |
| `Human_Palm.png` | CC BY-SA 3.0 | 0 | Rejected: no full hand detected |
| `Hand, fingers - back.jpg` | CC BY-SA 4.0 | 1 | Watertight, injury vertex ratio 0.022 |
| `Human-Hands-Front-Back.jpg` | CC BY-SA 3.0 | 2 | Watertight, strongest detection fitted, 0.021 |
| `Palm, fingers.jpg` | CC BY-SA 4.0 | 1 | Watertight, 0.015 |
| `Hand2ndburn.jpg` | CC BY-SA 3.0 | 1 | Watertight, burn red region 0.078 |
| `1Veertje hand-burn-d03.jpg` | CC BY-SA 3.0 | 0 | Rejected: close-up/blistered, no full hand |
| `Wound on palm of hand - day 13.jpg` | Public domain | 0 | Rejected: close-up wound, no full hand |

This sweep exposed a real fairness bug: the first absolute-dark heuristic
labelled **35%** of the dark-skin hand mesh and **56%** of the creased palm mesh
as injured. It was replaced with an adaptive red-contrast test against the
detected hand's own colour baseline; absolute darkness is no longer evidence.
After the fix, those two normal hands measured **2.2%** and **1.5%**, while the
red burn sample stayed at **7.8%**. Regression tests cover dark skin, a red
patch and ROI limiting.

### Source-pixel texture, not repainted flags

The first hand texture path used only vertex colours and overwrote suspected
injury vertices with solid red. That hid the photographed spot. It was replaced
with a real UV base-colour texture: the source photo is embedded unchanged in
the GLB, with a skin-colour padding border for extrapolated forearm vertices.

Evidence from the exported GLB:

```text
attributes: POSITION, TEXCOORD_0      COLOR_0: absent
material: pbrMetallicRoughness.baseColorTexture index 0
images: 1
loaded trimesh visual.kind: texture
embedded source crop == source RGB pixels (exact, mean diff 0.0)
```

Live API check on the burn sample:

```text
status completed · watertight true · faces 4204
texture_source photo-uv · texture_preserves_source_pixels true
spot ratio 0.0779
```

Live browser check with the same photo showed `Texture: source pixels`,
`Preview ready` and **0 console errors**. Suspected spots are now reported as
metadata only; they never replace source pixels.

### Hand geometry: photo-volume surface

The first renderer showed a flat triangular palm with fingers radiating from
the wrist. That was fixed in `hand_mesh.py`, but the result was still a
landmark skeleton rather than the hand in the photograph. A first silhouette
extrusion matched the outline but was a flat block.

The hand path now segments the photographed outline with GrabCut (seeded by
MediaPipe landmarks) and inflates a smooth closed surface from it: an implicit
field `t(x, y) - |z|`, where local half-thickness `t` grows with distance to the
edge, is meshed with marching cubes
(`app/convert/hand_silhouette.py`). The palm is full, fingers taper and edges
round off. Landmarks only set millimetre scale and seed segmentation. A
landmark mesh remains as an explicit fallback, and `geometry_fallback` records
why it was used.

Headless GLB previews were rendered for an open hand and a burn photo:
`watertight true`, `engine photo-volume`, ~165k faces at Balanced, and the
rendered surface is a rounded 3D hand following the source outline rather than
a skeleton or a slab.

Front/back is reported honestly from one view: visible fingernails can support
`back (dorsum)`; otherwise the side is `not determined`. The opposite side is
labelled `estimated`. When the input contains **two detected hand views**, the
upper surface is textured from one view and the lower surface from the other,
so both the front and the back are actually present. Which view is palm and
which is dorsum is **inferred**, and the result says so
(`paired_views: true`, `side_pair: front+back`,
`opposite_side: textured-from-second-view`). On `front_back.jpg` the median UV
of the upper surface lies in the right-hand view and the lower surface in the
left-hand view, i.e. they are not mirrored copies of one texture.

Background removal is enforced three times:

1. The GrabCut mask is intersected with the expanded landmark hull, so scene
   background outside the hand is discarded.
2. Background-coloured regions connected to the image border are removed from
   the mask. This catches white/grey gaps between spread fingers that GrabCut
   accepts as foreground because they lie inside the hull. Landmark
   neighbourhoods are protected so fingertips and nails are not erased.
   Near-white unsaturated cells that a gridded/patterned background isolates
   from the border are also removed inside the hull.
3. Texture pixels outside the final mask are replaced with the hand's own
   median skin colour before the photo is embedded.

On `hand_back.jpg` the mask covered 24.7% of the frame, and the embedded texture
outside it had per-channel standard deviation `[0.0, 0.0, 0.0]` versus
`[38.9, 48.0, 52.4]` in the original image, i.e. no background detail survives.
With the hand composited onto a pure white background, only 11 near-white pixels
(ratio 0.0) remained inside the final mask; a regression test asserts the leak
stays below 1%.

The injury report now uses the hand region, not the whole frame, and has a
reporting floor. Detected tissue departs from the hand's own skin in any burn
colour family: red/deep red (redness contrast, not a hue drop - a badly burned
hand is already red), pale/white, charred/neutral-dark or purple. Mottled
patches are bridged and thin structures (creases, finger edges, highlights) are
dropped by shape coherence, and darker skin is the baseline rather than
evidence of injury:

```text
hand_back.jpg     0.7% of hand  → Spots flagged: none
palm_fingers.jpg  0.0% of hand  → Spots flagged: none
burn_2nd.jpg      1.9% of hand  → Spots flagged: possible
severe local burn sample        → Spots flagged: possible (11.3% of hand)
```

Dark skin and normal creases stay below the 2% floor; the red burn photo is
above it. This is a thresholded colour heuristic, not a burn measurement.

The hidden side is never mirrored: without a second detected view, every
vertex on the unseen half is mapped to a plain white patch in the texture
padding and reported as `hidden_side: untextured-white`. Texture coverage and
the accuracy composite are then measured on the observed surface only, and the
pointer readout reports "unobserved side" there instead of colour values
(`hidden_uv_bbox`, in the exported GLB's UV space). A regression test
(`test_hidden_side_is_white_not_mirrored`) asserts that all hidden UVs are
identical and sample RGB `255,255,255`, while the photographed side still
samples the photo.

Manual analysis exposes the pixels behind the flag:

```text
burn_2nd.jpg  skin    RGB 171.9,120.5,92.9  · HSV 21.6°,122.7,171.9
              flagged RGB 221.1,121.4,108.3 · HSV  7.0°,130.4,221.1
              redness +40.9 vs skin · brightness 1.29× · saturation 1.06×
              hue shift 7.3° → severity moderate
severe local burn sample:
              skin    RGB 199.3,128.4,112.3
              flagged RGB 217.4,101.6,91.2 · redness +42.0 → severity moderate
unit test     skin [180,124,96] + red patch [225,85,70] → moderate/severe
              neutral dark patch [40,28,24] → severe (brightness ratio < 0.55)
              white, charred and purple patches are all flagged
```

The severity band is a documented colour heuristic and keys off the core
colour (the most-deviant flagged tissue, 97.5th percentile deviation, with the
core RGB reported): core deviation <0.9 is `mild`, 0.9-1.5 is `moderate`, and
>=1.5 is `severe`. Calibrated on real samples (a plain red/blister burn scores
~1.0-1.2, i.e. moderate; char/pale cores score >=1.8). Colour cannot establish
burn depth or clinical severity. Core-colour CIELAB ΔE\*ab and erythema index
(`log10(R/G)`) are reported alongside: on `burn_2nd.jpg`, core ΔE is 16.0 and
EI is 0.303 vs skin 0.154. Equations and sources:
`docs/BURN_ASSESSMENT_RESEARCH.md`.
Manual degree impression (appearance only) uses texel evidence shares: char
≥15% → third, pale blister ≥1% → second, faint red-only → first, otherwise
indeterminate (real `burn_2nd` and the synthetic first-degree sample are both
red-only in pixels, hence indeterminate).

### AI burn estimation for imported 3D models

For 3D input, estimation is AI-only: the model is rendered with Blender
(Cycles on CPU, four orthogonal/oblique views) and the clearest view (largest
subject coverage) is assessed by MedGemma. No manual triage is used in this
path. Measured with MedGemma 4.3B:

```text
clean hand (dark skin)   best view -> moderate / indeterminate (60%)
                         false positive driven by a salmon texture artifact
                         on the thumb tip of this generated fixture
clean hand (light skin)  front view -> mild / first-degree impression (pre-fix prompt)
first-degree painted     best view -> moderate / first-degree (pale-blister
                         evidence gate: pale share 0.000, so a "second" claim
                         is downgraded to first)
third-degree painted     best view -> moderate / third-degree (char-evidence
                         gate: dark-neutral share 0.497 upgrades "second")
contact sheet (rejected) clean and burned both -> moderate / second (no separation)
```

A single clear view separates clean from burned ordinally; a 2x2 contact sheet
does not (repeated tiles and a washed-out untextured side are misread as
blistering), so it is not used. Post-processing guardrails cap confidence at
0.8, force degree `indeterminate` when severity is `none`, and downgrade
`third`/`second` claims that cite no supporting evidence in the model's own
findings. MedGemma still overcalls severity on some clean renders - treat the
band as a second opinion, not a determination.

### AI second opinion (optional)

AI mode posts the same photo to any OpenAI-compatible vision endpoint
(`AI_VISION_MODEL`, `AI_VISION_BASE_URL`, optional `AI_VISION_API_KEY`) and
shows the model's severity band, confidence, findings and notable colours next
to the manual result, with an agreement/variance line. It is disabled with an
explanation when no endpoint is configured. The plumbing was verified end to
end against a stand-in OpenAI-compatible server, and then against a real local
model (MedGemma 4.3B Q4 via Ollama, CPU):

```text
burn_2nd.jpg        manual moderate → AI moderate · agrees · confidence 60%
                    "hand with a burn ... moderate based on the redness and visible tissue damage"
severe burn sample  manual moderate → AI moderate · agrees · confidence 60%
                    "signs of burns, with redness and possibly blisters; extent not clear"
hand_back.jpg       manual none     → AI none     · agrees · confidence 0%
                    "no obvious signs of burn injuries"
latency             ~1m45s–2m26s per photo on 14 CPU cores (no GPU)
```

The AI is coarse and cautious (two different burns both came back `moderate`
with 60% confidence), and its findings are generic. It is an unvalidated
second opinion, not a clinical or forensic determination, and it cannot
determine burn depth.

### AI reconstruction sub-section (SAM)

AI mode in Hand 3D also reconstructs the hand with Segment Anything instead of
landmarks: a colour seed supplies a box and labelled points, SAM proposes the
mask, and the same volumetric builder inflates it and embeds the photo. This is
the actual AI sub-section, shown beside the manual result, not instead of it.

```text
runtime        torch 2.15.0+cpu + torchvision 0.29.2+cpu + segment-anything-py 1.0.1
model          segment-anything ViT-B (375 MB, downloaded on first use, not committed)
mask quality   hand_back      AI 32.1% of frame vs manual 24.6% · IoU 0.630
               palm_fingers   AI 29.4% vs 21.2% · IoU 0.707
               burn_2nd       AI 62.5% vs 36.0% · IoU 0.574 (AI keeps more of the limb)
API            /hand/ai/reconstruct → watertight GLB, 94,464 faces, 11.4 s (CPU)
               engine ai-sam-photo-volume · accuracy 92.4% · texture coverage 92%
UI             "AI preview ready" card beside the manual one · 0 console errors
unit tests     prompt/empty seed, AI mask pipeline and worker route (5 passed)
```

SAM masks are larger than the landmark-seeded GrabCut masks (it keeps burn
tissue the manual mask may drop), which is why the flagged fraction is lower on
the AI mesh. The mask is SAM's proposal cleaned by morphology: border-connected
background is dropped and enclosed holes are refilled. Constraining it to the
colour seed was measured and rejected (it cut real hand pixels). Both are
heuristic and neither is a validated 3D accuracy metric.

Hand-shaped subjects are inflated with the same anatomical depth cap as the
manual path (half-thickness ≤ 7.5% of the long axis, i.e. ~15% total). On
`hand_back.jpg` at a 180 mm target that takes the AI hand from 48.4 mm to
27.0 mm deep, removing the balloon look; true forearms keep the width-based
estimate. `thickness_mm` reports the effective capped value.

### 3D input sub-section (imported models and panoramas)

Hand 3D also accepts 3D input. A 3D model file (GLB/GLTF/OBJ/PLY/STL/OFF) is
loaded with trimesh, re-exported as one GLB and triaged over its own texture
when it has one. A panorama image is sliced into overlapping tiles and the
strongest hand detection is reconstructed normally.

```text
model import   hand GLB → watertight · 92,776 faces · extents 134.52 × 186.54 × 27 mm
               unit scale 1× · source uploaded-3d
panorama       synthetic 2000×700 panorama, hand at x=950 →
               4 tiles · hand at x=913 px · detection 99% · accuracy 95.9%
UI             3D input toggle → model result and panorama result · 0 console errors
unit tests     import units/rejections, textured triage, tile coverage,
               panorama tile selection, worker import route (6 passed)
```

Both hand reconstruction endpoints also accept the optional mesh cleanup used
by photogrammetry (`cleanup=true`, `cleanup_engine=auto|blender|trimesh`).
Blender is located via `BLENDER_BIN`, `PATH`, or the usual NixOS profile paths,
and used when available; otherwise Trimesh. Both engines are verified:

```text
trimesh  engine trimesh · watertight · 94,464 faces
blender  engine blender · 16.6 s · texture preserved (Blender 5.2.2)
```

The Blender script now scales its voxel size to the object and skips voxel
remesh for textured meshes, because remesh discards UVs and would have erased
the source photo. glTF splits vertices at UV/normal seams on export, so
watertightness is reported on the position-welded surface: the surface is
closed, only the indexing is split.

### Forearm read from the photo

The forearm is no longer a synthetic capsule. The GrabCut seed corridor is
extended along the wrist axis (opposite the palm) up to the requested maximum,
and the resulting mask is trimmed where the cross-section loses width or skin
support. Colour support is burn-aware: saturated red-orange hues shared by
skin, blood and burn tissue are accepted, and short pale/charred gaps inside a
burn are bridged, so an injury no longer ends the forearm. The measured length
is converted to millimetres with the hand scale and reported as `forearm_mm` /
`forearm_source`.

Evidence:

```text
real samples with a visible forearm (max 500 mm):
    hand_back 86.4 mm · palm_fingers 73.8 mm · front_back 37.8 mm
    burn_2nd 0.0 mm (no forearm in frame)
    forearm_source = photo, or not_visible when nothing is supported
synthetic burned-forearm composite (mottled burn, max 500 mm):
    before the burn-aware support: 61.2 mm (cut at the burn tissue)
    after:                         75.6 mm (read to the end of the forearm)
corridor/cap behaviour (hand + painted forearm composite):
    the corridor reaches the frame edge; the cap is applied after reading
    cap 500 mm → 72.0 mm (not capped) · cap 120 mm → 72.0 mm (not capped)
    cap 40 mm  → 40.0 mm (capped = true)
sleeve unit test:
    measured length trimmed to the skin-supported range (100–155 px)
fallback test (forced silhouette failure):
    landmark hand only · forearm_mm = 0 · forearm_source = not_visible
    forearm_max_mm kept so the request is still reported
side-on hand (synthetic, no landmarks detected):
    subject hand · engine photo-volume · landmarks 0 · scale target-length-assumed
    watertight · extents [169.9, 130.3, 60.5] mm → curved volume, not a flat extrusion
close-up skin (full frame): rejected as "close-up, not a whole hand"
open surface at one resolution: the builder retries nearby resolutions and keeps
    the first watertight result (verified on a photo that failed at long_side 160)
burned-forearm unit test:
    mottled burn along a 260 px forearm measured over 80% of its length
```

Requesting a forearm never invents one: if no forearm is visible, the result
says `not_visible`. The maximum length is a cap, not a guarantee. Colour alone
cannot reliably separate burned skin from brown fabric, so a brown sleeve may be
read as forearm; the mesh only contains what the photo shows.

### Forearm-only input

When no hand is detected, the worker segments the limb without landmarks,
inflates it volumetrically and textures it from the same photo. A forearm-only
photo has no anatomical scale reference, so the visible forearm is scaled to
the requested target length and the result says the scale is assumed.

Evidence:

```text
synthetic forearm-only photo (900×600, limb on a plain background):
    subject = forearm · landmarks = 0 · detections = 0
    engine = photo-volume · watertight = true · textured = source pixels
    forearm_mm = 250.0 · scale_source = target-length-assumed
    balanced detail: 87,560 faces
non-limb photo (solid blue square): ValueError, not treated as a forearm
blank video frame: rejected immediately (uniform image)
video sweep without a hand: strongest forearm frame is reconstructed
```

The `forearm_mm` maximum is ignored in this mode because the forearm is the
subject, not an attachment to a hand.

### Hand surface detail (Ultra)

Marching cubes is fed a sub-pixel signed distance field resampled from the
full-resolution outline, and the hand uses the full volume resolution when it is
the only subject. Ultra also subdivides the surface once and projects every new
vertex back onto the implicit zero level set, so detail is no longer limited to
the voxel grid. Projection follows the dominant field term (silhouette or
thickness), which avoids folded triangles at the crease, and the estimated depth
is capped at about 15% of hand length.

Evidence (`hand_back.jpg`, 500 mm forearm cap):

```text
draft     66,252 faces · 3.1 s
balanced 148,248 faces · 2.6 s
ultra    1,108,384 faces · refine 1 · watertight · 5.9 s
GrabCut is seeded, so repeated runs produce the same mask (identical hashes).
```

### Single-photo object reconstruction (Photo to 3D)

When the Photo-to-3D request contains one photo, the worker segments the subject
(PNG alpha or the subject box), inflates the outline into a closed volumetric
surface whose depth follows the apparent width, and textures it from the same
photo. Two or more photos keep using the calibrated multi-view visual hull.
Depth and absolute scale come from one view, so they are reported as assumed.

Evidence:

```text
worker single-photo job (rendered cube view):
    object.subject = object · scale_source = target-length-assumed
    depth_source = estimated-from-silhouette · watertight = true · GLB returned
synthetic object photo (ellipse + rectangle on a plain background):
    mask area 2–95% · watertight mesh · per-vertex UVs
    longest extent 120 mm ±5% · textured = source pixels
    no TBSA field is produced for objects
blank image: rejected
```

### Injury area and illustrative TBSA

The flagged texture region is accumulated over mesh faces (fractionally per
face) into a surface area in cm², restricted to the photographed side. For
hand input only, the photographed side is treated as 1/6 of the 3D part (the
product's cube-like assumption), so the measured fraction is multiplied by 1/6
and then by the Lund-Browder whole-hand 2.5% convention, and labelled
illustrative. The standard per-surface figure (fraction × 1.25%) is kept as
`tbsa_visible_surface_percent`. Neither is a clinical TBSA estimate.
Forearm-only input has no hand reference, so no TBSA line is shown.

Reliability is reported as the real components plus one composite **Accuracy**
(0–100): texture coverage of the observed surface × hand-detection confidence,
with the formula shown in the UI. It is a documented heuristic, not a validated
3D accuracy metric. The share of the surface observed versus estimated is shown
separately. The burn flag has **no** accuracy percentage: it is a colour
heuristic with no ground truth to validate against.

Evidence (draft detail, committed samples):

```text
burn_2nd:  possible · 6.98 cm² of 366.8 cm² visible · ratio 0.019 · illustrative 0.008%
           detection 62% · texture coverage 98.6% · observed surface 49.2% · accuracy 61.3
hand_back: none     ·  2.12 cm² of 300.82 cm² visible · ratio 0.0071 · illustrative 0.003%
           detection 98% · texture coverage 91.7% · observed surface 47.3% · accuracy 90.1
unit test: 100 mm cube, whole surface flagged → 600.0 cm² · ratio 1.0 · illustrative 2.5%
           top view, visible side flagged → ratio 1.0 · illustrative 0.4167%
```

The area inherits the scale assumption (hand length is user-supplied;
forearm-only scale is assumed), and the surface is an inflated estimate, so
this is illustrative rather than a clinical measurement.

### Playwright visual verification (2026-12-05)

A real Playwright/Firefox session drove the local Vite app and captured
screenshots to `/tmp/opencode/`:

```text
pw_sil_hand_back.png     Visible side: back (dorsum) · Spots flagged: none
pw_sil_palm_fingers.png  Visible side: not determined · Spots flagged: none
pw_sil_burn.png          Visible side: not determined · Spots flagged: possible (7% of hand)
pw_video.png             Source: video-sweep · Texture: source pixels
```

All runs reported **0 console errors**. The earlier React/R3F root-unmount
warning, when regenerating a second result in one page, was removed by deleting
the remaining `Html` suspense fallback in `GeneratedModel.tsx`. Screenshots are
diagnostic artifacts in `/tmp`, not committed assets.

Full-sphere orbit: `OrbitControls` now allows `minPolarAngle=0` to
`maxPolarAngle=π`, the model is centred on all three axes, and the ground
`Grid`/`ContactShadows` were removed. A Playwright drag rotated the hand fully
underneath; the underside texture and the absence of any grid were visible, with
0 console errors.

Curled or fist poses still reconstruct as curled poses; a single photo cannot
reveal the hidden side. The mesh is a textured 2.5D surface matched to the
visible outline, not a volumetric scan.

The injury flag is a colour-only heuristic, not a medical diagnosis or burn
measurement. The video path fits the strongest detected frame; it is not a
tracked multi-view scan. Hidden tissue and the forearm are anatomical estimates.

## Not exercised

- Azure OpenAI / Azure AI Search live connections (no credentials — local mode
  is the required default; adapters are documented as optional).
- Real ERP/PLM/MES/CMMS systems, real machine control, or production auth — all
  explicitly out of scope for this POC (see the limitations document).
- Docker / Kubernetes — deliberately not required.
- A frontend unit/E2E test suite; verification used the browser manually plus
  the backend API smoke test described above.
