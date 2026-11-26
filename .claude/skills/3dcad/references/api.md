# REST API reference

Base URL: `http://localhost:8000/api/v1/conversion` (or set `VITE_API_URL` for the UI).

Start the backend from `backend/`:

```sh
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/convert` | multipart upload → `ConversionResult` (201) |
| GET | `/jobs` | prior conversions, newest first |
| GET | `/{id}` | one result |
| GET | `/{id}/download/{obj\|glb\|stl}` | generated file attachment |
| GET | `/capabilities` | local converter + optional provider states |

## Convert

Form fields:

- `file` — `.dxf` or `.svg` (required)
- `operation` — `extrude` (default) or `revolve`
- `depth_mm` — positive number, max `1000000` (default `10.0`)
- `unit_override` — `mm`, `cm`, `m`, `in`, `inch`, `ft`, or omitted
- `name` — optional label

```sh
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@part.dxf" \
  -F "operation=extrude" \
  -F "depth_mm=20" \
  -F "name=Bracket"
```

For SVG, units come from `viewBox` + the physical `width` attribute
(`mm`, `cm`, `in`, `pt`, `px` at 96 dpi); `unit_override` is ignored with a
warning. For DXF, `$INSUNITS` is used unless overridden.

## ConversionResult

```json
{
  "id": "CNV-XXXXXXXX",
  "name": "string",
  "source_filename": "string",
  "source_format": "dxf",
  "operation": "extrude",
  "status": "completed",
  "source_units": "mm",
  "unit_scale_to_mm": 1.0,
  "source_dimensions_mm": [100.0, 60.0],
  "output_bbox_mm": [100.0, 60.0, 20.0],
  "declared_dimensions_mm": [100.0, 60.0],
  "measurement_error_mm": 0.0,
  "depth_mm": 20.0,
  "profile_count": 1,
  "hole_count": 0,
  "vertex_count": 8,
  "face_count": 12,
  "watertight": true,
  "volume_mm3": 120000.0,
  "warnings": [],
  "created_at": "2026-11-24T...",
  "downloads": {
    "obj": "/api/v1/conversion/CNV-XXXXXXXX/download/obj",
    "glb": "/api/v1/conversion/CNV-XXXXXXXX/download/glb",
    "stl": "/api/v1/conversion/CNV-XXXXXXXX/download/stl"
  }
}
```

## Error behavior

Invalid input returns 400 (or 422 for malformed form fields) with a specific
`detail`: raster file, unsupported extension, empty upload, open or
self-intersecting profile, disjoint multi-part outlines, invalid depth/unit, or
oversized file (>10 MB). A failed conversion leaves no orphaned artifact
directory. Never expect a 500 for bad user input.

## Capabilities

```sh
curl -s http://localhost:8000/api/v1/conversion/capabilities
```

The local converter reports `status: "available"`. Optional providers
(`blender_mcp`, `rodin_image_to_3d`, `claude_design`) report
`status: "not_configured"` until actually set up. Do not claim otherwise.
