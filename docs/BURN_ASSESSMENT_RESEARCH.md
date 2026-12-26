# Burn assessment research basis

3DSculpt is now scoped **solely to medical/forensic burn assessment of the
hand and forearm**, for both Manual and AI modes. This note records the
literature the workflow is built on, the equations implemented, and what was
removed or deprecated. It is a triage/documentation aid, **not a medical
device** and not a substitute for clinical depth assessment.

## Primary sources

1. **Lund CC, Browder NC.** The estimation of areas of burns. *Surg Gynecol
   Obstet.* 1944;79:352–358. — Age-adjusted body-segment chart; the most
   accurate TBSA method when used correctly (BMJ, below).
2. **Hettiaratchy S, Papini R.** Initial management of a major burn:
   II—assessment and resuscitation. *ABC of burns*, BMJ 2004;329:101–103.
   doi:10.1136/bmj.329.7457.101 (PMC449823). — Palm (incl. fingers) ≈0.8% of
   TBSA; Lund–Browder compensates for age-related proportions; **erythema
   (superficial redness) must not be included in burn area**; depth is
   assessed by bleeding, sensation, appearance and blanching; Parkland
   formula table (4 mL × %TBSA × kg in 24 h, half in the first 8 h; urine
   output endpoint 0.5–1.0 mL/kg/h adults, 1.0–1.5 children).
3. **Burn classification by depth** (Tintinalli-based summary, via the Burn
   article): superficial = red without blisters, dry, painful; superficial
   partial-thickness = red with clear blisters, blanches, very painful;
   deep partial-thickness = yellow/white, less blanching; full-thickness =
   white/green/brown, leathery, no blanching, insensate; fourth-degree =
   black, charred eschar into fat/muscle/bone. **Only the Appearance column
   is observable in a photograph** — blanching, sensation, bleeding and
   texture are not, so photo-based degree is an impression, never a staging.

## Equations implemented

All colour comparisons are **relative to the same hand's own unflagged skin**
(the patient's baseline), never absolute thresholds — this avoids mislabelling
darker skin tones, the fairness failure mode the heuristics were built around.

- **CIELAB colour distance (CIE76 ΔE\*ab)** between core burn colour and skin:
  `ΔE = sqrt((L1−L2)² + (a1−a2)² + (b1−b2)²)` after sRGB→XYZ (D65)→Lab.
  Measured: real `burn_2nd` core ΔE = 16.0 (skin erythema index 0.154 → core
  0.303). Reported, not thresholded.
- **Erythema index** (Dawson-style proxy): `EI = log10(R/G)`, reported for
  skin and core colour and compared, not thresholded alone.
- **Core deviation severity** (ours, calibrated — not literature thresholds):
  per-pixel deviation combining redness increase, darkening, desaturation and
  hue shift vs skin; severity keys off the **core** (97.5th percentile):
  `<0.9 mild · 0.9–1.5 moderate · ≥1.5 severe`. Plain red flesh burns score
  ~1.0–1.2 (moderate); char/pale cores score ≥1.8 (severe). See
  `docs/VERIFICATION.md` for the measured table.
- **Depth evidence shares** (ours): within flagged tissue, the share that is
  near-black neutral (`dark_neutral_share`, char signature: 0.497 on the
  third-degree sample, 0.000 otherwise) and pale-blister texels
  (`pale_blister_share`: 0.023 blistered vs 0.000 flat red). These gate the
  AI's degree claims (see below).
- **Degree impression (appearance only, ours):** from evidence shares inside
  the flagged region relative to the hand's own skin — near-black neutral
  texels (`dark_neutral_share` ≥ 0.15 → third), pale blister texels
  (`pale_blister_share` ≥ 0.01 → second), faint red-only (`first`), otherwise
  `indeterminate`. Measured: synthetic third 0.497 dark / second 0.023 pale;
  a real second-degree sample is red-only in pixels (shares 0.000), hence
  indeterminate — colour cannot separate it from superficial erythema.
- **TBSA (illustrative):**
  `TBSA% = (burned area / photographed area) × photographed-side share × segment%`
  with segment% = Lund–Browder hand 2.5% total (1.25% per surface) and our
  documented 1/6-of-part photographed-side assumption. `tbsa_visible_surface_percent`
  (fraction × 1.25%) is kept for reference. **Caveat (BMJ): superficial
  erythema should be excluded from TBSA.** Colour alone cannot reliably
  separate superficial erythema from superficial partial-thickness red burns
  (measured: the real second-degree sample is red-only by pixel evidence), so
  the numeric line is labelled illustrative with that exclusion noted rather
  than auto-zeroed.
  Whole-body support: `body_segments.py` encodes the Lund–Browder diagram
  surfaces (per-surface % with age bands for half-head, thigh and lower leg —
  e.g. head surface 9.5% under 1 yr → 3.5% adult; trunk 13% per surface;
  forearm 1.5% per surface). For a selected anatomical surface segment,
  `TBSA% = photographed-surface fraction × segment surface %` (no 1/6
  share, which remains only the legacy hand/forearm part model). Overlapping
  subjects do not fail the reconstruction: landmark-bounded hand segmentation
  ignores the body behind the hand, and for other segments detected hands are
  cut out of the mask (`hands_excluded`, occluded area reported unobserved);
  frame-filling body photos bypass the hand close-up rejection.
- **Parkland (informational, optional weight input):**
  `V24 = 4 × TBSA% × weight(kg)` mL, half in the first 8 hours; titrate to
  urine output. Displayed as a guideline calculation only.

## Manual vs AI workflow (both inputs)

```text
2D photos ──► reconstruct (landmarks / silhouette / SAM) ──► textured mesh
3D model  ──► import ──► (AI-only: Blender renders ──► MedGemma)

Manual: texture colour families (red / pale / charred / purple) vs own skin
        → core colour (ΔE, erythema index, core deviation severity)
        → flagged area cm² → Lund–Browder TBSA (illustrative) → Parkland (opt.)
AI:     MedGemma severity + degree impression + confidence + findings
        → parser guardrails (confidence cap 0.8; degree needs cited evidence)
        → texture evidence gates (char share upgrades second→third;
          absent pale share downgrades second→first)
        → shown beside Manual with agreement, never instead of clinical review
```

Depth from colour remains an impression: the BMJ depth table's decisive
signs (blanching refill, pin-prick bleeding, sensation) are not in a photo.

## Scope: removed / deprecated non-medical features

Removed from the product surface (this change):
- Sidebar navigation: CAD Converter, Photo to 3D, Knowledge Hub, Copilot
  (routes still resolve by URL for back-compatibility; default landing is now
  the burn assessment).
- Promo site rewritten from CAD conversion to burn assessment; hero model is
  a reconstructed hand.

Phase-2 removal (documented, not yet deleted — backend routes/tests):
- Frontend pages: `CadConverter`, `PhotoTo3D` (object photogrammetry),
  `KnowledgeHub`, `Copilot`, asset explorer/studio, maintenance, integrations.
- Backend: conversion routes/core (`app/convert/` CAD path), knowledge/
  copilot/work-order/asset routes, demo pump seed data, mock ERP/CMMS.
- Worker: video-sweep endpoint (already unlinked from the UI), SfM paths.

Kept (medical core): hand/forearm reconstruction (photo, silhouette, SAM AI,
panorama), 3D model import + AI estimation, burn triage (Manual + AI),
TBSA/Parkland, Blender cleanup (optional), hover colour readout, glow.

## References

Full bibliography in [`ref.bib`](ref.bib): `lund1944`, `hettiaratchy2004`,
`wallace1951`, `osullivan2007`, `sharma2005`, `herndon2002` — each entry's
note field states how it is used above.

## Validation gaps (honest)

- No clinical ground-truth dataset: thresholds are calibrated on a handful of
  samples (2 real burns, synthetic degree samples). Prospective validation
  against clinician grading (e.g. Cohen's κ per degree, Fitzpatrick-stratified
  false-positive rates) is required before any accuracy claim.
- Lighting/colour calibration is uncontrolled (no colour checker); ΔE/EI are
  relative to same-image skin, which mitigates but does not remove this.
- MedGemma 4.3B overcalls mild burns on some clean renders and its degree
  discrimination is coarse; evidence gates bound the worst errors.
