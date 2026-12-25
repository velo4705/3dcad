# 3DSculpt — AI-Based 3D Hand/Forearm Reconstruction & Burn Area Estimation

**Medical/forensics proof of concept.** Reconstruct a hand or forearm in 3D
from photos (or import a 3D model), then estimate burn-like colour severity
and surface area — with deterministic Manual colour analysis and an optional
MedGemma AI second opinion. Research basis:
[`docs/BURN_ASSESSMENT_RESEARCH.md`](docs/BURN_ASSESSMENT_RESEARCH.md).
Not a medical device; not a diagnosis.

> Measure the deviation. Let the clinician judge the depth.

## Historical: MFG VisualIQ (manufacturing POC origin)

**Manufacturing Visual Intelligence Accelerator** — a local, offline-capable
proof of concept for a visual, knowledge-aware manufacturing workspace.
Its modules (CAD converter, demo pump, knowledge hub, copilot, maintenance)
are deprecated and unlinked from the UI as of the medical refocus; see the
limitations doc.

> See the asset. Understand the asset. Act with context and control.

MFG VisualIQ lets a user open a demo plant, explore a centrifugal pump in 3D and
select its components, ask questions grounded in uploaded manuals and SOPs with
**real citations**, inspect a bounded specialist-agent workflow trace, draft and
approve a maintenance work order, and simulate an image-to-3D intake job — all
on a normal laptop, with **no Docker and no cloud account required**.

Everything is synthetic and labelled **Demo data**. This is a POC, not a
production system. See [docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md](docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md).

---

## Contents

- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Local setup (no Docker)](#local-setup-no-docker)
  - [Backend](#backend)
  - [Frontend](#frontend)
- [Reset / seed data](#reset--seed-data)
- [Ports and URLs](#ports-and-urls)
- [What you can do](#what-you-can-do)
- [Testing](#testing)
- [Project layout](#project-layout)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)

---

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│  EXPERIENCE   React 19 · TypeScript · Vite · Tailwind          │
│  React Router · TanStack Query · Zustand · Recharts            │
│  Three.js / React Three Fiber / Drei (3D pump)                 │
└───────────────────────────┬───────────────────────────────────┘
                            │ REST / JSON  (/api/v1)
┌───────────────────────────▼───────────────────────────────────┐
│  APPLICATION  FastAPI · Pydantic v2 · SQLAlchemy 2 · SQLite    │
│  Services · bounded specialist orchestrator · typed adapters   │
└───────────────────────────┬───────────────────────────────────┘
                            │
┌───────────────────────────▼───────────────────────────────────┐
│  INTELLIGENCE Local FTS5 retrieval + deterministic fallback    │
│  Optional Azure OpenAI provider · mock ERP/BOM & CMMS adapters │
└───────────────────────────────────────────────────────────────┘
```

- **Experience** — a single asset workspace with four connected views (Asset
  Explorer, Knowledge Hub, Manufacturing Copilot, Maintenance Center), plus
  Asset Studio, Integrations and Settings.
- **Application services** — typed contracts, thin route handlers, seed data,
  a work-order state machine and a traceable 5-step workflow orchestrator.
- **Intelligence** — retrieval first, answer second. With no Azure credentials
  the app uses a deterministic local provider that still returns genuine
  retrieved excerpts and citations, and abstains when evidence is weak.

A *mock* ERP/BOM, CMMS and object-storage layer illustrates a replaceable path
to enterprise systems. VisualIQ complements systems of record (PLM/CAD,
ERP/BOM, CMMS/EAM, MES/Historian); it does not replace them.

---

## Prerequisites

- **Python 3.12+** (tested on 3.12/3.13; 3.14 works with current package versions)
- **Node.js 22 LTS+** (Node 24 works) and **npm 10+**
- No Docker, no Azure subscription, no external database

---

## Local setup (no Docker)

### Backend

**macOS / Linux**

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

cp .env.example .env          # optional — local mode works without it
python -m app.db.init_db      # create tables + seed demo data (idempotent)

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Windows PowerShell**

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt

copy .env.example .env
python -m app.db.init_db

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API runs at <http://localhost:8000>. Interactive OpenAPI docs at
<http://localhost:8000/docs>. Health check: `GET /api/v1/health`.

### Frontend

```bash
cd frontend
npm install
cp .env.example .env          # optional — defaults to http://localhost:8000
npm run dev
```

Open <http://localhost:5173>.

To point the frontend at a different API, set `VITE_API_URL` in `frontend/.env`.

### Run everything with one command

`scripts/dev.sh` starts the worker, backend and frontend in the background and
tracks them with PID files:

```bash
./scripts/dev.sh start      # worker :8010 · backend :8000 · frontend :5173
./scripts/dev.sh status
./scripts/dev.sh logs backend
./scripts/dev.sh restart
./scripts/dev.sh stop
```

Ports can be overridden (`WORKER_PORT=8011 BACKEND_PORT=8001 FRONTEND_PORT=5174`);
the backend is pointed at the worker's port and the Vite proxy follows
`BACKEND_PORT`. Logs and PID files live in
`/tmp/opencode/visualiq-dev` (override with `VISUALIQ_RUN_DIR`). On Nix, if
`LD_LIBRARY_PATH` is unset the script discovers the 64-bit loader libraries
itself. If a port is already held by a process the script did not start, it
reports that instead of killing it.

### Optional: Azure OpenAI mode

Local mode is the default. To enable grounded synthesis with Azure OpenAI, set
these in `backend/.env` (see [.env.example](.env.example)):

```
AZURE_OPENAI_ENDPOINT=...
AZURE_OPENAI_API_KEY=...
AZURE_OPENAI_API_VERSION=2024-10-21
AZURE_OPENAI_DEPLOYMENT=...
```

Restart the backend. `GET /api/v1/health` will report `mode: "azure"`; the
Copilot UI will show Azure mode. Never commit real credentials.

---

## Reset / seed data

Seeding is idempotent — restarting does not duplicate records and does not lose
work you created. To force a clean reseed:

```bash
cd backend
python -m app.db.init_db --reset     # if supported by your version
# otherwise: stop the server, delete backend/data/visualiq.db and rerun init_db
```

Local data lives in `backend/data/` (SQLite DB, uploads, generated artefacts)
and is gitignored.

---

## Ports and URLs

| Service | URL |
| --- | --- |
| Frontend (Vite) | http://localhost:5173 |
| Backend API | http://localhost:8000/api/v1 |
| OpenAPI docs | http://localhost:8000/docs |
| Health | http://localhost:8000/api/v1/health |

CORS is restricted to the two local origins above.

---

## What you can do

A full end-to-end story is supported:

1. Open the **Overview** dashboard and see seeded plant/asset metrics.
2. Open **Asset Explorer** → **PUMP-DEMO-001**.
3. Rotate/zoom the 3D pump and select the **impeller** or **bearings**.
4. See the component metadata and demo BOM reference; context carries forward.
5. Upload a PDF/TXT/MD manual in **Knowledge Hub**.
6. Ask a component-specific question in **Manufacturing Copilot** and get an
   answer with genuine retrieved citations.
7. Inspect the **agent trace**: context, retrieval, diagnostic and parts lookup.
8. Request a maintenance work-order draft, edit it and submit it.
9. Approve or reject it through the simulated workflow.
10. Upload an image in **Asset Studio**, create a job and download its task prompt.
11. See which integrations are mock versus configured in **Integrations**.
12. Restart locally without losing persisted SQLite records.
13. Open **CAD Converter** to turn a real DXF/SVG vector drawing into a
    dimensionally-correct 3D solid, preview it, verify its measurements, and
    download OBJ/GLB/STL.
14. Convert a whole folder of raster drawings (`.webp/.png/.jpg`) in batch. See
    [Dataset batch conversion](docs/DATASET_BATCH.md).

---

## CAD conversion (real, dimensional)

The **CAD Converter** (`/cad-converter`) is not a simulation. It reads exact
coordinates and units from **DXF/SVG vector drawings**, builds a solid by
extrusion or revolution, checks the output bounding box against the source
dimensions, and exports real **OBJ / GLB / STL** files.

```bash
curl -X POST http://localhost:8000/api/v1/conversion/convert \
  -F "file=@part.dxf" -F "operation=extrude" -F "depth_mm=20"
```

For a 100 × 60 mm rectangle extruded 20 mm, the result reports
`output_bbox_mm: [100, 60, 20]`. Raster photos are deliberately rejected —
they cannot carry trustworthy measurements. External routes (Blender MCP,
Rodin, Claude Design) are listed as `not_configured` and are visual only.

See [docs/CAD_CONVERSION.md](docs/CAD_CONVERSION.md) for the workflow,
verification matrix, and the limits of what is proven.

---

## Testing

**Backend**

```bash
cd backend
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pytest -q
ruff check app tests
```

**Frontend**

```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

Results of the tests actually run in this environment are recorded in
[docs/VERIFICATION.md](docs/VERIFICATION.md).

---

## Project layout

```
visualiq/
├── backend/                 FastAPI application, services, agents, tests
│   ├── app/
│   │   ├── api/routes/      Thin REST handlers under /api/v1
│   │   ├── agents/          Bounded specialist workflow steps
│   │   ├── core/            Config, upload/security helpers
│   │   ├── db/              Engine, session, init + seed
│   │   ├── models/          SQLAlchemy entities
│   │   ├── schemas/         Pydantic v2 contracts
│   │   ├── services/        Business logic
│   │   ├── providers/       LLM provider abstraction (local / Azure)
│   │   ├── adapters/        Mock ERP/BOM, CMMS, optional Azure Search
│   │   └── seed/            Synthetic demo data
│   ├── tests/               Service, API and safety tests
│   └── requirements*.txt
├── frontend/                React 19 + Vite application
│   └── src/
│       ├── components/      Layout, UI kit, 3D scene
│       ├── hooks/           TanStack Query data hooks
│       ├── pages/           Overview, Asset Explorer, Studio, Knowledge,
│       │                    Copilot, Maintenance, Integrations, Settings
│       ├── store/           Zustand client state
│       ├── types/           API contracts
│       └── lib/             API client + utilities
├── docs/
│   ├── CONCEPT.md                              Concept & relevance (from PPTX)
│   ├── CAD_CONVERSION.md                       2D→3D converter workflow & limits
│   ├── POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md
│   └── VERIFICATION.md                         Actually-run test/build results
├── .env.example
└── README.md
```

---

## Troubleshooting

- **Port already in use** — change `--port` for uvicorn and `VITE_API_URL` /
  Vite port for the frontend.
- **`python` not found (Windows)** — use `py -3.12` or the activated venv's
  `python.exe`.
- **Dependencies fail to build on very new Python** — prefer Python 3.12 or
  3.13 and reinstall the venv.
- **Frontend shows connection errors** — confirm the backend is running and
  `VITE_API_URL` points to it; check CORS origins in `backend/app/core/config.py`.
- **Empty knowledge search** — the three seeded documents are synthetic; upload
  your own PDF/TXT/MD, or search for terms like *vibration*, *bearing*,
  *lubrication* or *seal*.
- **Uploads rejected** — only `.pdf`, `.txt` and `.md` (documents) and common
  image types (Asset Studio) are accepted, with a size limit.

---

## Documentation

- [Solution concept & relevance](docs/CONCEPT.md)
- [CAD conversion (2D→3D)](docs/CAD_CONVERSION.md)
- [CAD converter test campaign](docs/CAD_TEST_CAMPAIGN.md)
- [POC limitations & production backlog](docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md)
- [Verification results](docs/VERIFICATION.md)

---

*Working concept / POC. Not an official Infosys product or endorsement. All
assets, documents, metrics and integrations are synthetic demo data. No machine
control, no real systems.*
