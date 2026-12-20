# One image serves the whole demo: FastAPI + the built React dashboard on one
# port. Works unchanged on Render (Docker runtime, uses $PORT) and on a
# Hugging Face Docker Space (app_port 7860).

# ---------- stage 1: build the dashboard ----------
FROM node:20-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund || npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- stage 2: python runtime ----------
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860 \
    FRONTEND_DIST=/app/frontend/dist

# Hugging Face Spaces expects the container to run as uid 1000 in dev mode.
RUN useradd -m -u 1000 user
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r backend/requirements.txt

COPY --chown=user backend/ backend/
# The dashboard's Metrics tab reads the 30-seed ablation summary through
# /api/benchmarks, which resolves this file from the repository root.
COPY --chown=user benchmark_results.json benchmark_results.json
COPY --from=frontend --chown=user /build/dist frontend/dist

USER user
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','7860')).read()"

CMD ["sh", "-c", "uvicorn main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-7860}"]
