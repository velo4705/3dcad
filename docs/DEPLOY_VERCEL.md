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

Production 404s with a separate static `website` service, so the promo is now a
second HTML entry in the same Vite build:

- `frontend/index.html` is the promo at `/`, with its own assets in `frontend/public/site/`
- `frontend/app/index.html` is the app at `/app`, with React Router `basename="/app"`
- service `frontend` (`frontend/`, Vite, two HTML inputs) owns all non-API paths
- service `backend` (`backend/`, FastAPI, entrypoint `app.main:app`) owns `/api`
- the frontend service has a plain SPA rewrite `/app/(.*)` → `/app/index.html`
- binding on `frontend`: `{type: service, service: backend, format: url, env: BACKEND_URL}`

Both services are internal until a top-level rewrite targets them. Frontend
requests use same-origin `/api/v1/...`, which the rewrite routes to the backend;
this works because a static SPA cannot read a runtime binding (bindings resolve
only in functions). The `BACKEND_URL` binding is declared for any server-side
code added to the frontend service later.

Backend data paths fall back to `/tmp/visualiq` when `VERCEL` is set and no
durable paths are configured, so the stateless `/convert/download` flow works
without SQLite.

Verified with `npx vercel@latest dev --local --listen 4326 --yes` (Vercel CLI
68.9.0, no auth): Vercel detected both services. `/` returned 200 with the
promo title "3DSculpt. Draw it flat. Shoot it real. Hold it in 3D."; `/app/`
and `/app/hand-3d` returned 200 with the app title;
`/api/v1/health` returned 200 from FastAPI. A raster WEBP upload with a spec
posted to `/api/v1/conversion/convert/download` returned a ZIP with
`source_format: webp`, bbox `[100,60,8]`, `measurement_error_mm: 0.0`,
watertight. On this Nix machine the backend needs `LD_LIBRARY_PATH` pointing at
a GCC lib dir; a normal Vercel Python runtime has `libstdc++` available.

**Important for the deployed site:** in Services mode, `VITE_API_URL` must be
**unset** on Vercel. The app calls same-origin `/api` paths and the top-level
rewrite sends them to the backend service. A leftover placeholder such as
`https://<your-backend-host>` produces an invalid fetch URL. The client now
ignores known placeholders, but the variable should be deleted from the Vercel
project's Environment Variables and the project redeployed.

**Worker-dependent pages are unavailable on the Vercel deployment.** Hand 3D
(photos and video sweep) and Photo to 3D call the separate photogrammetry
worker, which is not one of the deployed services. The backend proxies to
`PHOTOGRAMMETRY_WORKER_URL` (default `http://127.0.0.1:8010`), which does not
exist inside a serverless function, so those pages report the worker as not
reachable and disable generation. The worker itself cannot run on Vercel: it
needs OpenCV, scikit-image and MediaPipe (excluded from the backend bundle for
the 500 MB limit) plus native libraries such as `libEGL`/`libGL`. To use those
pages from a hosted frontend, run the worker on a reachable host and set
`PHOTOGRAMMETRY_WORKER_URL` on the backend service. The CAD converter, Knowledge
Hub, Copilot and the rest of the workspace do not need the worker.

**Previously confirmed:** service names `backend` and `frontend`, and the
`frontend → backend` binding as `BACKEND_URL`. **New request:** the promo site
comes first, so `website` was added as a third service at `/` and the app moved
to `/app`.

## From this workspace to vercel.app, step by step

The local repo is on branch `main` with remote
`https://github.com/velo4705/3DSculpt.git`, but that GitHub repository does not
exist yet (HTTP 404) and no GitHub credentials are available in this session.

1. Create an **empty** GitHub repository named `3DSculpt` under `velo4705` (do not
   add a README or license, so the first push is clean).
2. Push this workspace:

   ```sh
   cd /home/nix/Projects/visualiq
   git push -u origin main
   ```

3. In vercel.com → **Add New → Project** → import `velo4705/3DSculpt`.
4. Keep **Root Directory** at the repository root (`./`). The root `vercel.json`
   declares both services; do **not** pick `frontend` or `backend`.
5. Leave Framework/Build/Output at the defaults detected from `vercel.json`.
   `VITE_API_URL` must be unset; `BACKEND_URL` is generated by Vercel from the
   binding — never set it yourself.
6. **Deploy.** `/` serves the promo site; `/app` serves the Vite app; `/api/...` reaches the FastAPI service.

## Adding it to vercel.app (summary)

One project, one domain, three services. Push to Git, import the repo in
vercel.com, keep the root directory at `./`, and deploy. The promo site is the
front door at `/`; the dashboard is at `/app`.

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

**Bundle size:** a clean install of `requirements.txt` is ~366 MB unzipped.
It was ~506 MB while `svgpathtools` pulled in `scipy` (~140 MB), which is at
Vercel's 500 MB function limit; the SVG reader now uses `svg.path` instead.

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
  object storage for `data/`. Set `VITE_API_URL` on Vercel to it **only** for
  that separate-backend topology.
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
# Hand 3D worker (local only) needs MediaPipe native libraries:
export LD_LIBRARY_PATH=/nix/store/j7qx4s4mr17j1wqgvqdzj33lmrnzb387-gcc-16.2.0-lib/lib:/nix/store/ji36842higmp6b06hbbpmzbd59g1c07c-zlib-1.3.2/lib:/nix/store/x7d1v0lbqayqnikicyfcx049p8b8c3sk-libglvnd-1.7.0/lib
uvicorn worker.app:app --host 127.0.0.1 --port 8010

# leave VITE_API_URL unset for Vercel Services mode
npx vercel@latest deploy --prod
```

For the optional Gemini Vision path, set these **backend service** environment
variables in the Vercel project (not `VITE_*`):

```sh
GEMINI_API_KEY=...                    # Google AI Studio key, free tier is fine
GEMINI_MODEL=gemini-3.8-flash         # primary
GEMINI_FALLBACK_MODELS=models/gemini-3.5-flash-lite,models/gemini-3.5-flash,models/gemini-3.1-flash-lite
GEMINI_MIN_INTERVAL_SECONDS=0.2
GEMINI_RETRY_DELAY_SECONDS=0.5
GEMINI_REQUEST_TIMEOUT_SECONDS=12
GEMINI_TOTAL_BUDGET_SECONDS=40
```

`models/...` prefixes are accepted and normalised. The adapter tries the primary
model first, then each fallback in order on rate limits (429), model errors
(404) or 5xx; authentication errors (401/403) are not retried. It waits at least
`GEMINI_MIN_INTERVAL_SECONDS` between calls, and `GEMINI_RETRY_DELAY_SECONDS`
before each fallback. On 429 it honors `Retry-After`, capped at 3 s. The whole
chain is bounded by `GEMINI_TOTAL_BUDGET_SECONDS` so it cannot exceed Vercel's
60 s function duration.
`GEMINI_FALLBACK_MODEL` is still accepted as a single-model alias. Gemini
free-tier quotas are enforced per model per project, so switching models can
recover from an RPM/RPD limit — it cannot bypass an exhausted project-level cap. Create the key at
https://aistudio.google.com/app/apikey. If it is absent, the Vision checkbox
returns a clear `503` and local tracing remains available.

## AI second opinion for burns (optional)

AI mode in Hand 3D calls any OpenAI-compatible vision endpoint from the backend
service. Unlike the photogrammetry worker, this is just an HTTP call, so it can
work on the Vercel deployment when the endpoint is reachable:

```sh
AI_VISION_MODEL=medgemma:4b                     # enables AI mode
AI_VISION_BASE_URL=http://127.0.0.1:11434/v1    # default (local Ollama)
AI_VISION_API_KEY=...                          # only if the endpoint needs one
AI_VISION_TIMEOUT_SECONDS=120
```

For a local Ollama server: `ollama pull medgemma:4b` (or any vision model) and
set `AI_VISION_MODEL` to that tag. `http://127.0.0.1` only works when the backend
runs on the same machine as the model server; on Vercel, point
`AI_VISION_BASE_URL` at a publicly reachable endpoint. Nothing is sent anywhere
unless AI mode is both configured and ticked, and the manual analysis never
uses the network.

Avoid `gemma-4-26b-a4b-it` for this path: although it is multimodal, Gemini API
image requests to Gemma 4 have been returning `400 INVALID_ARGUMENT` since
1 Nov 2026. Use a Flash model.
