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

## Not exercised

- Azure OpenAI / Azure AI Search live connections (no credentials — local mode
  is the required default; adapters are documented as optional).
- Real ERP/PLM/MES/CMMS systems, real machine control, or production auth — all
  explicitly out of scope for this POC (see the limitations document).
- Docker / Kubernetes — deliberately not required.
- A frontend unit/E2E test suite; verification used the browser manually plus
  the backend API smoke test described above.
