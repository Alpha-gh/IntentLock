FROM node:22-slim AS web-builder

WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.11-slim

WORKDIR /app

ENV USE_STUB_SERVICE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml ./
COPY src/ src/
RUN pip install --no-cache-dir -e .

# Copies data/results/, data/trusted/, and data/models/ (when present)
COPY data/ data/
COPY docs/sample_events.json docs/sample_events.json
COPY --from=web-builder /app/web/dist ./web/dist

RUN addgroup --system appgroup \
    && adduser --system --ingroup appgroup appuser \
    && mkdir -p /app/.cache/llm \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/api/health', timeout=3)"

CMD uvicorn intentlock.api.main:app --host 0.0.0.0 --port ${PORT:-8000}
