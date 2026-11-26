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

## Authentication

This session has no Vercel login. Vercel CLI (`npx vercel@latest`, v67) reports
`Logged out`. A real deployment needs one of:

- **`npx vercel login`** interactively in your terminal, then `npx vercel deploy`, or
- **`VERCEL_TOKEN=... npx vercel deploy --token=...`** (create a token at
  vercel.com → Settings → Tokens).

Without auth, `npx vercel deploy --temporary` creates an **anonymous temporary
deployment** with a claim link, but anonymous temporary sites currently return
**HTTP 403** until you claim them at the printed `claimUrl` in a logged-in
browser session.

## The honest limitation: the Python backend

The FastAPI backend is **not** a drop-in Vercel serverless function here:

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
