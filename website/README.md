# 3DSculpt website

A standalone, no-build landing page for the project. It opens in any browser
and needs no install step.

```sh
cd website
python3 -m http.server 8080
```

Open <http://localhost:8080>. `preview.png` is a full-page preview of the design.

## What is real on this page

- The hero model is the real GLB generated from the dimensioned bracket drawing,
  rendered live with Three.js. Drag to orbit, scroll to zoom, and use the
  pause control. The `60 × 60 × 10 mm` caption is the converter's measured result.
- `assets/drawing.png` is the authored 2D drawing with its annotations.
- `assets/model-front.png` and `assets/model-side.png` are real renders of the
  generated mesh from two camera angles.
- No logos, testimonials, customer counts or invented metrics are shown.

## Files

- `index.html` — page structure
- `site.css` — page styles, imports `tokens.css` and `base.css`
- `tokens.css`, `base.css` — Hallmark Rim theme scaffold
- `app.js` — Three.js viewer
- `assets/` — real model and drawing files
- `vendor/` — local Three.js modules, no CDN needed for the viewer

The fonts load from Fontshare and Google Fonts; the page falls back to system
faces offline.
