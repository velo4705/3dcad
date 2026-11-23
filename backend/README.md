# MFG VisualIQ — Backend

Offline-first FastAPI backend for the MFG VisualIQ proof of concept. All records are
synthetic and labelled **Demo data**. Nothing connects to PLCs, plant systems, or the
internet by default.

## Requirements

Python 3.12+ (developed against 3.14). No Docker and no cloud credentials required.

## Setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # tests + ruff
cp .env.example .env               # optional; defaults work with no .env
```

## Run

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API base: `http://localhost:8000/api/v1`
- Health: `http://localhost:8000/api/v1/health` (also `/health`)
- Interactive docs: `http://localhost:8000/docs`
- CORS allows only `http://localhost:5173` and `http://127.0.0.1:5173`

On every startup the app creates the schema, rebuilds the SQLite FTS5 index from the
chunk table, and seeds demo assets/components/docs/integrations/activity **idempotently**.

## Database initialization

The runtime uses the documented `Base.metadata.create_all` path in
`app/db/init_db.py::initialize_database`. Alembic is included as an alternative:

```bash
alembic upgrade head       # initial revision delegates to Base.metadata.create_all
```

Both paths are safe to run against an existing database.

## Data directory

`backend/data/` is a gitignored runtime directory:

- `data/visualiq.db` — SQLite database
- `data/uploads/` — uploaded manuals and job images stored as opaque UUID-named blobs

Uploads are validated by extension (`.pdf`, `.txt`, `.md` for knowledge; common image
formats for jobs), capped at 10 MB by default, stripped to a safe basename, and written
with generated names. Uploaded bytes are never executed or interpreted as paths.

## Modes

- **local-demo** (default): deterministic local answer synthesis, SQLite FTS5 retrieval,
  mock ERP/CMMS adapters.
- **azure**: set `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, and
  `AZURE_OPENAI_DEPLOYMENT`. The optional `openai` SDK is then used for synthesis.
  Azure AI Search is an optional stub and is never needed locally.

## Retrieval and citations

`POST /api/v1/knowledge/documents` ingests TXT/MD/PDF into ~800-character chunks with
overlap and indexes them in FTS5. `POST /api/v1/knowledge/search` returns scored
chunks with page/section/source metadata. The copilot **always retrieves first**; if
nothing is relevant it abstains and returns no citations. Every citation references a
chunk ID that came from retrieval.

## Main endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/health` | status and mode |
| GET | `/api/v1/dashboard` | counts, activity, runs |
| GET | `/api/v1/assets`, `/api/v1/assets/{id}`, `/api/v1/assets/{id}/components` | asset explorer |
| GET/POST | `/api/v1/asset-jobs` | image-to-3D intake jobs |
| GET | `/api/v1/asset-jobs/{id}/task-prompt` | downloadable .txt task package |
| GET/POST/DELETE | `/api/v1/knowledge/documents` | knowledge documents |
| POST | `/api/v1/knowledge/search` | FTS retrieval |
| POST | `/api/v1/copilot/chat` | grounded answer + workflow steps |
| GET | `/api/v1/copilot/runs/{run_id}` | persisted response |
| GET/POST/PATCH | `/api/v1/work-orders` | work orders |
| POST | `/api/v1/work-orders/{id}/submit\|approve\|reject` | state machine |
| GET | `/api/v1/integrations` | mock/optional integration status |

## Vector 2D → 3D conversion (real, offline)

`POST /api/v1/conversion/convert` accepts a DXF or SVG vector drawing and builds a
dimensionally-correct solid. Multipart fields: `file` (required, `.dxf`/`.svg`),
`operation` (`extrude` default, or `revolve`), `depth_mm` (default `10.0`),
`unit_override` (`mm`/`cm`/`m`/`in`/`inch`/`ft`) and `name`. DXF units come from
`$INSUNITS`; SVG units come from `viewBox` plus `width`/`height`. It returns a
`ConversionResult` with `output_bbox_mm`, `measurement_error_mm`, watertight/volume
metrics, and `downloads.{obj,glb,stl}`. The source bbox and exported files are
verified before the job is marked completed. Raster files are rejected — only
vector input is metrically convertible.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/conversion/convert` | convert a DXF/SVG upload (multipart, 201) |
| GET | `/api/v1/conversion/jobs` | list conversions, newest first |
| GET | `/api/v1/conversion/capabilities` | local converter + optional providers |
| GET | `/api/v1/conversion/{id}` | conversion metadata |
| GET | `/api/v1/conversion/{id}/download/{obj\|glb\|stl}` | download exported mesh |

Artifacts and JSON metadata are stored under `data/conversions/{id}/` (gitignored
via `data/`). On this Nix machine, imports may need `LD_LIBRARY_PATH` pointing at a
GCC lib directory containing `libstdc++.so.6`; this is environment setup, not a
code dependency. External Blender/Rodin/Design-to-3D routes remain `not_configured`
and are listed only in `/capabilities`.

## Quality checks

```bash
pytest -q
ruff check .
```
