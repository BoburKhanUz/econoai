# EconoAI backend image. Two builds from this file (docker-compose.yml):
#   api    — default, light (no document parsing libraries)
#   worker — EXTRAS=docs: adds Docling + CPU torch for PDF parsing (ADR-011), ~1.7 GB larger,
#            plus ~0.7 GB of baked Docling models (layout, table structure, RapidOCR)
#            and Tesseract OCR with Uzbek (Latin, Cyrillic), Russian and English data (ADR-020)
FROM python:3.11-slim

ARG EXTRAS=""

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir "uv>=0.9,<1"

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache ${EXTRAS:+--extra $EXTRAS}

# Worker only: Docling's layout, table-structure and RapidOCR models are baked into the image, so a parse
# never downloads them (no Hugging Face call at run time: offline demo, no rate-limit failures).
# docker-compose.yml points the worker at them with DOCLING_ARTIFACTS_PATH. Retried: a build may hit
# Hugging Face rate limits too. Before an image layer is cached this needs the network once.
RUN if [ "$EXTRAS" = "docs" ]; then \
      for i in 1 2 3 4 5; do \
        HF_HOME=/tmp/hf docling-tools models download layout tableformer rapidocr -o /opt/docling-models \
          && break; \
        [ "$i" = 5 ] && exit 1; echo "model download failed (attempt $i), retrying in $((i * 20))s"; \
        sleep $((i * 20)); \
      done; \
      rm -rf /tmp/hf && chmod -R a+rX /opt/docling-models; \
    fi

# Worker only: Tesseract OCR for scanned PDF pages (ADR-020; Docling calls the `tesseract` command). Debian
# packages, Apache-2.0, language data included (no download at run time). Placed after the heavy layers so
# they stay cached.
RUN if [ "$EXTRAS" = "docs" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-uzb tesseract-ocr-uzb-cyrl \
         tesseract-ocr-rus tesseract-ocr-eng \
      && rm -rf /var/lib/apt/lists/* \
      && tesseract --list-langs; \
    fi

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
