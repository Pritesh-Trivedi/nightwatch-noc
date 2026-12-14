FROM node:20-bookworm-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.10-slim-bookworm AS demo
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
RUN python -m backend.demo_data --destination /demo

FROM python:3.10-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    NIGHTWATCH_STATIC_DIR=/app/static NIGHTWATCH_DEMO_DIR=/app/demo PORT=10000
WORKDIR /app
COPY --from=demo /usr/local/lib/python3.10/site-packages /usr/local/lib/python3.10/site-packages
COPY --from=demo /app/backend /app/backend
COPY --from=demo /demo/baseline/nightwatch.db /app/demo/baseline/nightwatch.db
COPY --from=demo /demo/revised/nightwatch.db /app/demo/revised/nightwatch.db
COPY --from=frontend /build/frontend/dist /app/static
RUN useradd --create-home --uid 10001 nightwatch
USER nightwatch
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn backend.production:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --limit-concurrency 16"]
