# Deploying on Vercel

There are two kinds of output in this project, with different Vercel stories.

## What deploys cleanly on Vercel today

### 1. The promo website (`website/`) — static, no build

It is plain HTML/CSS/JS. It deploys exactly as-is; no commands, no secrets.

- `website/vercel.json` is provided (`outputDirectory: "."`).
- Served fonts load from Fontshare/Google; everything else is local.

### 2. The app frontend (`frontend/`) — Vite SPA

- `frontend/vercel.json` is provided (`vite`, `npm run build`, `dist`, SPA rewrite).
- It is a static build. Point it at a backend you control:

  ```sh
  # in the Vercel project's environment
  VITE_API_URL=https://api.your-backend.example
  ```

- The backend must allow the Vercel origin: set `VISUALIQ_CORS_ORIGINS` on the
  backend to your `https://<app>.vercel.app` URL. The backend's default CORS
  list only includes `localhost:5173` / `127.0.0.1:5173`.

## Services mode (single project, two services)

The repo root now has a `vercel.json` using Vercel **Services**:

- service `backend` (`backend/`, FastAPI, entrypoint `app.main:app`)
- service `frontend` (`frontend/`, Vite)
- public rewrite `/api/(.*)` → `backend`; catch-all `/(.*)` → `frontend`
- binding on `frontend`: `{type: service, service: backend, format: url, env: BACKEND_URL}`

Both services are internal until a top-level rewrite targets them. Frontend
requests use same-origin `/api/v1/...`, which the rewrite routes to the backend;
this works because a static SPA cannot read a runtime binding (bindings resolve
only in functions). The `BACKEND_URL` binding is declared for any server-side
code added to the frontend service later.

Backend data paths fall back to `/tmp/visualiq` when `VERCEL` is set and no
durable paths are configured, so the stateless `/convert/download` flow works
without SQLite.

Verified with `npx vercel@latest dev --local --listen 4321` (no auth): Vercel
detected both services, `/` returned 200 from Vite, `/api/v1/health` returned
200 from FastAPI, and a multipart POST to `/api/v1/conversion/convert/download`
returned a ZIP with `[100,60,8]`, watertight. On this Nix machine the backend
needs `LD_LIBRARY_PATH` pointing at a GCC lib dir; a normal Vercel Python
runtime has `libstdc++` available.

**Confirmed with the project owner:** service names `backend` and `frontend`;
public routing `/api/(.*)` → backend and `/(.*)` → frontend on one domain, with
the promo `website/` intentionally not a service; and the single binding
`frontend → backend` as `BACKEND_URL`.

## From this workspace to vercel.app, step by step

The local repo is on branch `main` with remote
`https://github.com/velo4705/3dcad.git`, but that GitHub repository does not
exist yet (HTTP 404) and no GitHub credentials are available in this session.

1. Create an **empty** GitHub repository named `3dcad` under `velo4705` (do not
   add a README or license, so the first push is clean).
2. Push this workspace:

   ```sh
   cd /home/nix/Projects/visualiq
   git push -u origin main
   ```

3. In vercel.com → **Add New → Project** → import `velo4705/3dcad`.
4. Choose **Root Directory** (below) → **Deploy**.
5. Add the environment variable only for the frontend target.

## Adding it to vercel.app

Deploy from your Git host — no local CLI login needed. Push this repository to
GitHub/GitLab/Bitbucket, then on vercel.com → **Add New → Project** → import
it, and pick **what to deploy** via **Root Directory**. Two clean options:

**Promo website** — the simplest and guaranteed target:
- Root Directory: `website`
- Framework: **Other** / no build · Build Command: *(empty)* · Output Directory: `.`
- No environment variables.
- `website/vercel.json` already encodes `outputDirectory: "."`.

**App frontend** (static Vite SPA):
- Root Directory: `frontend`
- Framework: **Vite** · Build `npm run build` · Output `dist`
- `frontend/vercel.json` already encodes this + an SPA rewrite.
- Environment variable `VITE_API_URL` = `https://<your-backend-host>`.
- See the backend note below; a backend on Vercel alone will not persist.

### If you use the Vercel CLI instead

Locally: `npx vercel@latest login` (interactive), then `npx vercel@latest deploy
--prod`, or `VERCEL_TOKEN=... npx vercel@latest deploy --prod`. Anonymous
`--temporary` deployments return **HTTP 403** until claimed in a logged-in
browser at the printed `claimUrl`.

## You only need generation and download? Then no database

The **conversion core does not use SQLite at all**. `convert_file()` reads a DXF/SVG,
builds the solid, verifies it and writes OBJ/GLB/STL. The database and job
metadata exist for the *other* app features (assets, knowledge, copilot, work
orders) and for "Recent conversions" history.

For a pure generate-and-download flow use:

```
POST /api/v1/conversion/convert/download
```

It returns one `application/zip` containing `result.json` plus the OBJ/GLB/STL
files, writes only to a temporary directory, and removes it before responding.
Nothing is persisted, and a follow-up `GET /conversion/{id}` returns 404 by
design. Verified: a 200 response with `result.json`, `plate.obj`, `plate.glb`,
`plate.stl`, `[100,60,8]`, watertight, zero retained job directories.

That makes the converter itself a good fit for serverless. Keep in mind:

- it still needs a **writable temp directory** (set `VISUALIQ_DATA_DIR=/tmp` on Vercel);
- the compiled wheels (shapely, trimesh, manifold3d, ezdxf) must be available in
  the serverless Python runtime. The app frontend on Vercel can call this
  endpoint directly if those wheels are provided.

## The honest limitation: the full Python backend

The *full* FastAPI app (with assets, knowledge, copilot, work orders and history)
is **not** a drop-in Vercel serverless function here:

- It writes to `backend/data/` — a SQLite DB (`visualiq.db`), uploaded originals,
  and `data/conversions/{id}/` OBJ/GLB/STL. Vercel serverless has a **read-only
  filesystem except `/tmp`, ephemeral per invocation**. Nothing persisted in
  `/tmp` survives across requests.
- It expects a long-running uvicorn process with startup seeding.
- The CAD converter (shapely, trimesh, manifold3d, ezdxf) needs compiled wheels
  that may not be available in Vercel's Python serverless runtime.

**Recommended topology for Vercel:**

- Deploy `website/` and `frontend/` on Vercel.
- Run `backend/` on a persistent host (VM / container with writable disk, or a
  PaaS) with a real database (`DATABASE_URL=postgresql://...`) and durable
  object storage for `data/`. Set `VITE_API_URL` on Vercel to it.
- Or redesign the backend as stateless serverless + external Postgres + object
  storage + ephemeral `/tmp` for mesh export — that is a real piece of work and
  is **not** done here.

## Commands

```sh
# promo website
cd website
npx vercel@latest login            # once, interactive
npx vercel@latest deploy --prod

# app frontend
cd ../frontend
# set VITE_API_URL in the Vercel project env
npx vercel@latest deploy --prod
```
