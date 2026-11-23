# Downloaded sample 2D vector drawings

Real files fetched from public sources for CAD-converter test fixtures. All files
are non-empty and were content-checked on download: DXF bodies contain a
`SECTION`/`ENTITIES` structure; the SVG begins with an XML declaration and
`<svg ...>` root. Every file is well under the 2 MB cap. No conversion was run
as part of collection — this manifest only records source, license, and visible
geometry/unit information.

## License / provenance notes

- Nine DXF files come from the **ezdxf** repository (owner `mozman`). The
  repository is **MIT** licensed (`LICENSE`: "Copyright (c) 2020 Manfred
  Moitzi"), and these files are its example / test / integration-test data.
  Individual data files may originate from third parties; no per-file license
  claim is made beyond the repository-level MIT license.
- One SVG comes from **Wikimedia Commons** and is **CC0 1.0** (public-domain
  dedication, attribution not required), as declared in its Commons
  `extmetadata`.

## Files

### 1. `AC1003_LINE_Example.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/integration_tests/data/AC1003_LINE_Example.dxf
- **Size:** 2,566 bytes
- **License / source:** MIT (ezdxf integration-test data)
- **Geometry:** very small legacy R12-style drawing (`$ACADVER` = AC1003);
  13 `LINE` entities and 9 `ARC` entities. Header extents X ≈ 0 → 3.625.
- **Dimensions / units:** **unknown — drawing units only.** No `$INSUNITS` or
  `$MEASUREMENT` header; real-world scale is not stated.

### 2. `ASCII_R12.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/integration_tests/data/ASCII_R12.dxf
- **Size:** 6,766 bytes
- **License / source:** MIT (ezdxf integration-test data)
- **Geometry:** ASCII DXF R12 (`AC1009`); 2 `LINE` entities and 1 `INSERT`
  (block reference) — useful for testing block-insert handling. Header extents
  X ≈ 9.97 → 17.43.
- **Dimensions / units:** **unknown — drawing units only.** No unit header.

### 3. `Leica_Disto_S910.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/integration_tests/data/Leica_Disto_S910.dxf
- **Size:** 7,564 bytes
- **License / source:** MIT (ezdxf integration-test data)
- **Geometry:** R12 (`AC1009`) drawing exported from a Leica Disto S910 laser
  distance meter: 11 `POINT`, 10 `LINE` and 11 `TEXT` entities. Text labels are
  numbered photo references (e.g. `1 (IMG_20160506_121212.jpg)` … `11 (...)`),
  i.e. a measured-point/sketch survey layout.
- **Dimensions / units:** **unknown — drawing units only.** No unit or extents
  header; a laser distance device implies real distances but none are stated
  in the file.

### 4. `POLI-ALL210_12.DXF`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/integration_tests/data/POLI-ALL210_12.DXF
- **Size:** 25,234 bytes
- **License / source:** MIT (ezdxf integration-test data)
- **Geometry:** R12 (`AC1009`); 30 old-style `POLYLINE` entities with 101
  `VERTEX` and 30 `SEQEND` records, plus 1 `3DFACE`. Header extents X ≈ -6 → 18.
  Useful for legacy polyline vertex traversal.
- **Dimensions / units:** **unknown — drawing units only.** No unit header.

### 5. `circle_radius_le_0.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/examples_dxf/circle_radius_le_0.dxf
- **Size:** 14,979 bytes
- **License / source:** MIT (ezdxf example data)
- **Geometry:** DXF R2013 (`AC1027`); only 2 `CIRCLE` entities. It is an
  edge-case fixture exercising circles with zero/negative radius handling.
  Header extents X ≈ -100 → 100.
- **Dimensions / units:** header declares `$INSUNITS = 6` (metres) and
  `$MEASUREMENT = 1` (metric), but this is a degenerate-radius test file, so a
  meaningful real-world size cannot be inferred — effectively **drawing units
  only**.

### 6. `forms.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/examples/addons/optimize/forms.dxf
- **Size:** 76,336 bytes
- **License / source:** MIT (ezdxf example data)
- **Geometry:** DXF 2018 (`AC1032`); 33 `LWPOLYLINE`, 2 `ELLIPSE` and 5
  `CIRCLE` entities — a good mixed 2D-shape sample for the optimize-addon demos.
  Header extents X ≈ -246 → 770.
- **Dimensions / units:** header declares `$INSUNITS = 4` (millimetres), though
  `$MEASUREMENT = 0` is also set; treat as **stated header units, real-world
  scale not independently verified**.

### 7. `1_polylines.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/examples/edgeminer/1_polylines.dxf
- **Size:** 82,846 bytes
- **License / source:** MIT (ezdxf example data)
- **Geometry:** DXF 2018 (`AC1032`); 52 `LINE`, 22 `ARC` and 9 `TEXT` entities
  forming outline geometry used by the edge-miner addon. Header extents
  X ≈ 119.5 → 345.4.
- **Dimensions / units:** header declares `$INSUNITS = 6` (metres) and
  `$MEASUREMENT = 1` (metric); the extents are ~119–345 drawing units, so the
  real-world scale is ambiguous — **stated header units only**.

### 8. `houses_of_parliament_georeferenced.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/tests/test_01_dxf_entities/houses_of_parliament_georeferenced.dxf
- **Size:** 228,897 bytes
- **License / source:** MIT (ezdxf test data)
- **Geometry:** DXF 2018 (`AC1032`); a single `LWPOLYLINE` — a georeferenced
  building footprint of the Palace of Westminster (Houses of Parliament).
  Header extents X ≈ -5709 → 26949.
- **Dimensions / units:** file name says "georeferenced" and the large
  coordinates are consistent with a projected coordinate system, but the
  header declares `$INSUNITS = 1` (inches). **Exact real-world unit / CRS is
  unknown — do not assume the header is correct.**

### 9. `usa.dxf`
- **Source URL:** https://raw.githubusercontent.com/mozman/ezdxf/master/examples/addons/drawing/data/usa.dxf
- **Size:** 299,555 bytes
- **License / source:** MIT (ezdxf example data)
- **Geometry:** DXF R2013 (`AC1027`); 59 `LWPOLYLINE` entities forming a
  simplified outline/map of the USA. Good multi-polyline sample.
- **Dimensions / units:** **unknown — drawing units only.** `$INSUNITS = 0`
  (unitless), `$MEASUREMENT = 0`; no real-world scale stated.

### 10. `ISO5457_A4_template.svg`
- **Source URL:** https://upload.wikimedia.org/wikipedia/commons/1/11/Technical_Drawing_Template_%28ISO_5457_1999_Size_A4%29.svg
- **Commons page:** https://commons.wikimedia.org/wiki/File:Technical_Drawing_Template_(ISO_5457_1999_Size_A4).svg
- **Size:** 289,275 bytes
- **License / source:** **CC0 1.0** (public-domain dedication, attribution not
  required), author Steven Baltakatei Sandoval; per Wikimedia Commons
  `extmetadata`.
- **Geometry:** SVG 1.1 technical-drawing sheet template: 348 `<path>`,
  2 `<rect>`, 163 `<text>`, 111 `<g>` elements — border frame, title block and
  dimensioning guides typical of an ISO drawing sheet.
- **Dimensions / units:** **A4 sheet, 297 × 210 mm**, explicitly stated:
  `viewBox="0 0 297 210"`, `width="297mm"`, `height="210mm"`, per ISO 5457:1999.
