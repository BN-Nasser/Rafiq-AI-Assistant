# Rafiq AI Assistant - all-in-one image.
# Build:  docker compose build
# Run:    docker compose up        (api only, sqlite + local chroma)
#         docker compose --profile full up   (api + mysql + redis + chroma)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System libs kept minimal; document/voice extras are optional at runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN mkdir -p data outputs

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "config.server:app", "--host", "0.0.0.0", "--port", "8000"]
