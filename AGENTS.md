# AGENTS.md — MFG VisualIQ

Instructions for AI coding agents working in this repository with OpenCode.
Read this before changing anything.

## What this is

A **proof of concept** for a manufacturing visual-intelligence workspace:
3D asset exploration, document-grounded Q&A with real citations, a bounded
specialist-agent trace, a work-order approval flow, and simulated image-to-3D
intake. It runs locally with **no Docker and no cloud credentials**.

See `docs/CONCEPT.md` for the product narrative and
`docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md` for what is real vs simulated.

**CAD conversion is real, not simulated:** `app/convert/` turns DXF/SVG vectors
into dimensionally-correct OBJ/GLB/STL meshes. See `docs/CAD_CONVERSION.md`.

## Non-negotiable guardrails

1. **Never fabricate citations.** Every citation must come from a chunk actually
   retrieved by the backend. The frontend must not invent or edit citations.
2. **No machine control.** Never add PLC/machine/safety-system writes or real
   enterprise connections. All integrations stay mock/optional/local.
3. **Label synthetic data.** Seeded assets, metrics, geometry and approvals are
   Demo data / illustrative / simulated. Keep those labels visible.
4. **Abstain when evidence is weak.** If retrieval finds nothing relevant, say
   the knowledge base has insufficient evidence; do not guess.
5. **Keep agents bounded.** Specialist steps stay typed, explicit, traceable and
   read-only by default. Consequential actions require human review.
6. **Never overclaim.** Do not describe this POC as production-ready or imply
   measured productivity gains.
7. **CAD conversion is vector-only.** Only DXF/SVG are metrically convertible.
   Never present raster/image-to-3D output as dimensionally correct; external
   Blender/Rodin/Design routes stay `not_configured` unless actually set up.

## Layout

- `backend/` — FastAPI, Pydantic v2, SQLAlchemy 2, SQLite + FTS5.
  - `app/api/routes/` thin HTTP handlers; keep logic in `services/`.
  - `app/agents/`, `app/providers/`, `app/adapters/` — orchestration and
    replaceable providers/adapters.
  - `app/convert/` — real vector 2D→3D converter (DXF/SVG → OBJ/GLB/STL).
  - `app/seed/` — synthetic demo records. `tests/` — pytest + HTTPX.
- `frontend/` — React 19 + TypeScript + Vite + Tailwind.
  - `src/pages/` screens; `src/components/three/` is the procedural 3D pump;
    `src/hooks/` TanStack Query; `src/store/` Zustand; `src/types/api.ts`
    mirrors the backend contract.
- `docs/` — concept, limitations/backlog, verification results.

## Commands

Backend (from `backend/`):

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
python -m app.db.init_db            # create + seed (idempotent)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
pytest -q
ruff check app tests
```

Frontend (from `frontend/`):

```bash
npm install
npm run dev                         # http://localhost:5173
npm run build
npm run typecheck
npm run lint
```

Whole local stack (worker + backend + frontend) in the background:

```bash
./scripts/dev.sh start              # stop | restart | status | logs
```

On this Nix machine, PDF extraction needs
`LD_LIBRARY_PATH` pointing at a GCC lib directory containing `libstdc++.so.6`.

## API contract

All endpoints are under `/api/v1`. When changing a route, update
`frontend/src/types/api.ts`, the corresponding hook in `frontend/src/hooks/`,
`docs/VERIFICATION.md`, and any affected test in the same change. Object shapes
are documented in the root `README.md` and were the shared contract used to
build both halves.

## Git identity

Use the repository's configured Git identity for every commit. Never pass
`-c user.name=...` or `-c user.email=...` overrides: this repo belongs to the
user's GitHub account (`velo4705 <velocity4293@gmail.com>`) and Vercel blocks
deployments whose commit author is an agent identity.

## Working style

- Preserve working code; make incremental changes and re-run the checks above.
- Report only tests you actually ran, with their real output.
- Prefer small, honest fixes over broad rewrites.
- Update `docs/POC_LIMITATIONS_AND_PRODUCTION_BACKLOG.md` whenever a capability
  changes between real / simulated / optional / future.
