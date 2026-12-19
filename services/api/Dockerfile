# EconoAI backend image. Two builds from this file (docker-compose.yml):
#   api    — default, light (no document parsing libraries)
#   worker — EXTRAS=docs: adds Docling + CPU torch for PDF parsing (ADR-011), ~1.7 GB larger
FROM python:3.11-slim

ARG EXTRAS=""

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir "uv>=0.9,<1"

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache ${EXTRAS:+--extra $EXTRAS}

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# /data: uploaded files and the Docling model cache (a named volume shared by api and worker).
RUN useradd --create-home --uid 10001 econoai && mkdir -p /data && chown econoai:econoai /data
ENV STORAGE_DIR=/data HF_HOME=/data/hf-cache MPLCONFIGDIR=/tmp/matplotlib
USER econoai

EXPOSE 8000
# Default: API. The worker service overrides the command with `python -m app.worker`.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
