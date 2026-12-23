# Rafiq AI Assistant — Setup Guide

Two supported ways to run Rafiq. **Docker is the easy path** and does
not need a source checkout; **Conda** is for running from a clone.

| | Docker | Conda |
|---|---|---|
| Needs | Docker Engine/Desktop + Compose v2 | Miniconda/Anaconda + this repo |
| Python | 3.11 (inside the image) | 3.11 (env named `rafiq`) |
| Images/env | `bnnasser/rafiq-ai-assistant` (public) | `requirements/environment.yml` + lock files |
| Data | Docker named volumes | `./data`, `./logs`, `./outputs` |

## Option A — Docker (recommended)

Download `install.sh` (or clone the repo), then:

```bash
bash install.sh --docker
```

That pulls the public image, creates `.env` if missing, starts the
API, waits for the health check, and prints the URL:
<http://localhost:8000>. No Docker Hub login is needed to pull.

Manual equivalent:

```bash
cp .env.example .env        # add at least one AI provider key
docker compose up -d
docker compose ps           # api should become (healthy)
```

Useful variants:

```bash
bash install.sh --docker --with-whatsapp   # + WhatsApp bridge (QR in logs)
bash install.sh --docker --tag full        # + Playwright Chromium image
docker compose --profile workers up -d     # + Celery worker + Flower
docker compose --profile full up -d        # + MySQL + Redis + Chroma
docker compose down                        # stop; data volumes are kept
```

Notes:

- The default run is self-contained: SQLite + local Chroma in the
  `rafiq-data` volume. Redis/Chroma/MySQL are opt-in profiles.
- The `full` profile needs `MYSQL_ROOT_PASSWORD` set in `.env`, and
  `DATABASE_URL=mysql+pymysql://root:<password>@mysql:3306/rafiq`
  if you want the API to actually use MySQL instead of SQLite.
- Flower is at <http://127.0.0.1:5555>, the WhatsApp bridge status at
  <http://127.0.0.1:3001/status>. Both are localhost-only.
- The WhatsApp session lives in the `whatsapp-session` volume; scan
  the QR code once (`docker compose logs -f whatsapp`).

## Option B — Conda (from a checkout)

```bash
bash install.sh --conda            # full install + start
bash install.sh --conda --core-only --no-run
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Conda
powershell -ExecutionPolicy Bypass -File install.ps1 -Docker
```

Manual equivalent:

```bash
conda env create -f requirements/environment.yml   # env "rafiq", Python 3.11
conda activate rafiq
cp .env.example .env                  # add your API keys
python scripts/check_install.py --full
python graph/main.py                  # http://localhost:8000
```

`requirements/environment.yml` also provides ffmpeg, tesseract, poppler and
Node.js (WhatsApp bridge) from conda-forge, so no `sudo apt` step is
needed. Playwright's Chromium binary is separate:

```bash
python -m playwright install chromium
```

## Configuration

Copy `.env.example` to `.env` and fill in what you use. Every key is
optional, but Rafiq needs at least one model: an API key
(`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GOOGLE_API_KEY`,
`GROQ_API_KEY`) or a local Ollama model. Never commit or share `.env`.

The first Conda run starts the setup wizard (`graph/setup.py`), which
writes `config/config.json` and `config/envs/*.env` locally. Those
files are gitignored and excluded from Docker images.

## Dependencies & lock files

- `requirements/base.txt` — core direct dependencies, bounded ranges.
- `requirements/extra.txt` — optional feature packs (OCR, browser
  automation, channels, meeting notes). Host-only packages carry
  platform markers.
- `requirements/dev.txt` — test dependencies (`pytest`).
- `requirements/full.lock.txt` — full pinned resolution (core + extra),
  universal, Python 3.11. This is what the installer installs.
- `requirements/core.lock.txt` — pinned core-only resolution.
- `requirements/docker.lock.txt` — pinned Linux resolution with
  CPU-only Torch; this is what the Docker image installs.

Regenerate after changing a requirements file (needs
[uv](https://docs.astral.sh/uv/)):

```bash
uv pip compile --universal --python-version 3.11 requirements/base.txt -o requirements/core.lock.txt
uv pip compile --universal --python-version 3.11 requirements/base.txt requirements/extra.txt -o requirements/full.lock.txt
uv pip compile --python-version 3.11 --python-platform x86_64-unknown-linux-gnu --torch-backend cpu --emit-index-url requirements/base.txt requirements/extra.txt -o requirements/docker.lock.txt
```

## Troubleshooting

- `bash install.sh --check` reports what is installed/configured.
- `bash install.sh --dry-run --docker` prints commands without running.
- API not healthy: `docker compose logs -f api` (Docker) or
  `logs/rafiq-installer.log` (Conda).
- Port 8000 busy: stop the other process, or set `RAFIQ_PORT` for the
  standalone Compose file the installer generates.
- Import errors in Conda: make sure the env is active
  (`conda activate rafiq`) and re-run `bash install.sh --conda`
  (it is safe to repeat; `.env` and data are never overwritten).

After regenerating `requirements/docker.lock.txt`, keep the
`--extra-index-url https://download.pytorch.org/whl/cpu` line at its top:
the `torch==...+cpu` pins only exist on the PyTorch CPU index.
