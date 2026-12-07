# Deploying the demo to one public URL

The app is a FastAPI backend plus a Vite/React dashboard. `backend/main.py`
serves the built dashboard at `/` and the API on its existing routes, so one
process and one port carry everything. `frontend/src/api/client.js` already
calls the API on the same origin, so there is nothing to configure in the UI.

## Option A: Render, free plan (no card)

Render needs a Git repository it can read.

1. Push this repo to GitHub (public or private; Render can read private repos
   through its GitHub app).
2. On Render: **New > Web Service**, pick the repo.
3. Language: **Docker**. Plan: **Free**. Region: **Frankfurt**.
4. Health check path: `/health`. Leave the start command empty; the image's
   `CMD` handles it and Render injects `PORT`.
5. Create. First build takes a few minutes (npm build + pip install).

Or commit `render.yaml` and use **New > Blueprint**, which reads the same
values.

Free plan behaviour worth knowing: the service sleeps after 15 minutes with no
traffic and takes about a minute to wake on the next request, and the
filesystem is ephemeral. The simulation lives in memory per process, so a
restart just resets the demo to its initial state.

## Option B: Hugging Face Docker Space (paid plan required)

Docker and Gradio Spaces now require a paid plan (PRO for personal accounts);
free accounts can only create Static Spaces and up to 2 ZeroGPU Gradio Spaces.
If you have PRO:

1. **New > Space**, SDK **Docker**, blank template, CPU Basic.
2. The Space's `README.md` needs this front matter:

   ```yaml
   ---
   title: Ambulance MAS
   emoji: 🚑
   colorFrom: blue
   colorTo: gray
   sdk: docker
   app_port: 7860
   pinned: false
   ---
   ```

3. Push this repo to the Space repo (`git push space main`). The `Dockerfile`
   already builds the frontend, listens on `$PORT` (7860 by default) and runs
   as uid 1000.

## Local run

    # build the dashboard once
    cd frontend && npm ci && npm run build && cd ..

    # install and run the API (serves the built dashboard too)
    python3 -m venv .venv
    .venv/bin/pip install -r backend/requirements.txt
    .venv/bin/uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000

Open http://localhost:8000. `/health` answers `{"status":"ok"}`, and
`/api/scenarios`, `/api/map` and `/api/sim/*` are the API.

## Docker

    docker build -t ambulance-mas .
    docker run -p 8000:8000 -e PORT=8000 ambulance-mas

## Checks

    .venv/bin/python -m pytest backend/tests -q      # 29 tests
    curl -s localhost:8000/health
    curl -s localhost:8000/api/scenarios
