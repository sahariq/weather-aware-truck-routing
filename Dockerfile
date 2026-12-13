# One image, one process: Django answers /api and serves the built React app.
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.13 /uv /usr/local/bin/uv
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev
COPY backend ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN useradd --system app
USER app
ENV PATH="/app/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# One worker with threads, because the cache and the one-request-a-second limit live in memory.
# The long timeout covers a first plan, which waits its turn at the free routing server.
CMD ["sh", "-c", "gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 1 --threads 8 --timeout 120 --no-control-socket"]
