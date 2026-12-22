# Rafiq AI Assistant — application image (public: bnnasser/rafiq-ai-assistant)
#
# Build (default runtime):
#   docker build -t bnnasser/rafiq-ai-assistant:latest .
# Build (full: + Playwright Chromium for computer-use):
#   docker build --target browser -t bnnasser/rafiq-ai-assistant:full .
# Run:
#   docker compose up -d          # api only, sqlite + local chroma
#
# The same image is reused for the Celery worker and Flower with a
# different command (see docker-compose.yml). The WhatsApp Node bridge
# and the Electron desktop UI are intentionally NOT in this image.
#
# SECURITY: this image is published publicly. .dockerignore excludes
# .env, config/envs/*.env, config/config.json, data/, logs/, WhatsApp
# sessions and credential files. Never add a secret via build args.

# ---------- builder ----------
FROM python:3.11-slim-bookworm AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

# Build tools only for the few packages without wheels; they do not
# reach the runtime image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libffi-dev \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
# Lock first: this layer is cached until dependencies actually change.
# requirements-docker.lock.txt is the pinned resolution of
# requirements.txt + requirements-extra.txt with CPU-only Torch.
COPY requirements-docker.lock.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --upgrade pip \
    && pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-docker.lock.txt \
    && pip check

# ---------- runtime ----------
FROM python:3.11-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH" \
    ANONYMIZED_TELEMETRY=False \
    CHROMA_TELEMETRY_ENABLED=False \
    POSTHOG_DISABLED=1 \
    HOME=/app/data/home \
    HF_HOME=/app/data/cache/huggingface \
    MPLCONFIGDIR=/app/data/cache/matplotlib \
    XDG_CACHE_HOME=/app/data/cache

# Runtime system tools: ffmpeg (voice), tesseract (OCR),
# poppler (PDF), libgl/libglib/libgomp (opencv/scikit-learn).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        ffmpeg \
        tesseract-ocr \
        poppler-utils \
        libgl1 \
        libglib2.0-0 \
        libgomp1 \
        fonts-noto-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 rafiq \
    && useradd --uid 10001 --gid rafiq --home-dir /app --shell /usr/sbin/nologin rafiq

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=rafiq:rafiq . .
RUN mkdir -p data logs outputs config/envs \
        data/home data/cache/huggingface data/cache/matplotlib \
    && chown -R rafiq:rafiq data logs outputs config/envs

USER rafiq
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python scripts/healthcheck.py || exit 1

CMD ["python", "-m", "uvicorn", "config.server:app", "--host", "0.0.0.0", "--port", "8000"]

# ---------- browser (full) ----------
# Adds the Playwright Chromium binary + OS libraries for computer-use.
# Published as the :full tag; the default image stays leaner.
FROM runtime AS browser

USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && python -m playwright install --with-deps chromium \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/* /root/.cache /tmp/* \
    && find /ms-playwright -name '*.zip' -delete \
    && chown -R rafiq:rafiq /ms-playwright

USER rafiq
