# Build Angular once, then serve its static browser output from FastAPI.
FROM node:24-bookworm-slim AS frontend-builder

WORKDIR /workspace/ai-shopping-agen
COPY ai-shopping-agen/package.json ai-shopping-agen/package-lock.json ./
RUN npm ci
COPY ai-shopping-agen/ ./
RUN npm run build


# Shared Python base keeps the build and runtime interpreter identical.
FROM python:3.12-slim AS python-base

# Install the locked Python/LangChain/Fleet environment.
FROM python-base AS python-deps

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project


# Small runtime image: one FastAPI process serves /api and the Angular app.
FROM python-base AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_ENV=production \
    FRONTEND_DIST_DIR=/app/static \
    WEB_CONCURRENCY=1 \
    PORT=8000 \
    PATH=/app/.venv/bin:$PATH

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=python-deps /app/.venv /app/.venv
COPY --chown=10001:10001 . /app
COPY --from=frontend-builder --chown=10001:10001 \
    /workspace/ai-shopping-agen/dist/ai-shopping-agen/browser /app/static

RUN useradd --system --uid 10001 --create-home appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.getenv('PORT', '8000') + '/api/health', timeout=4).read()"

CMD ["sh", "-c", "exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1}"]
