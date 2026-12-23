<div align="center">

<img src="assets/rafiq-icon.svg" alt="Rafiq AI Assistant" width="160" height="160"/>

# Rafiq AI Assistant

### Your multi-agent Agentic OS — memory, meetings, messaging, and computer use in one self-hosted assistant

**رفيق — مساعدك الذكي متعدد الوكلاء، بذاكرة طويلة المدى وتكاملات حقيقية، بيشتغل على جهازك أو سيرفرك**

[![Docker Pulls](https://img.shields.io/docker/pulls/bnnasser/rafiq-ai-assistant?style=for-the-badge&logo=docker&logoColor=white&label=Docker%20Pulls)](https://hub.docker.com/r/bnnasser/rafiq-ai-assistant)
[![Docker Image Size](https://img.shields.io/docker/image-size/bnnasser/rafiq-ai-assistant/latest?style=for-the-badge&logo=docker&logoColor=white&label=Image%20Size)](https://hub.docker.com/r/bnnasser/rafiq-ai-assistant)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-1C3C3C?style=for-the-badge)](https://github.com/langchain-ai/langgraph)
[![License](https://img.shields.io/badge/License-Apache--2.0-blue?style=for-the-badge)](LICENSE)

[Quick Start](#-quick-start) · [Features](#-features) · [Architecture](#-architecture) · [Configuration](#-configuration) · [Docker Images](#-docker-images) · [FAQ](#-faq) · [بالعربي](#-بالعربي)

</div>

> **TODO (maintainer):** add real screenshots here. No placeholder screenshots are used, so nothing on this page is broken or misleading.

---

## What is Rafiq?

**Rafiq** (رفيق, "companion") is a self-hosted, multi-agent AI assistant built around **LangGraph** orchestration and long-term **ChromaDB** memory. Instead of a single chatbot window, Rafiq is a set of specialized agents — memory, meetings, email, computer use, code, and messaging channels — behind one API and dashboard, reachable from WhatsApp, Telegram, and the web UI.

You bring your own model keys (OpenAI, Anthropic, Google Gemini, Groq — or a local Ollama model), your data stays in your own volumes, and every integration is opt-in through environment variables.

---

## ✨ Features

| | Capability | Details |
|---|---|---|
| 🧠 | **Persistent memory** | Long-term recall with ChromaDB vector storage — projects, preferences, and conversation context survive across sessions |
| 📅 | **Meetings & calendar** | Zoom scheduling via Server-to-Server OAuth, Google Meet + Google Calendar sync with reminders, natural-language dates ("tomorrow at 5 PM") |
| 💻 | **Computer & browser use** | Playwright-driven browser automation for searching, navigating, and interacting with web UIs |
| 📄 | **Document intelligence** | PDF / Word / Excel parsing (DeepDoc-based), structured report generation with python-docx, pandas, matplotlib |
| 🛠️ | **Developer workspace** | Isolated, organized project generation — full-stack scaffolding with separated database / API / model layers |
| 💬 | **Messaging channels** | WhatsApp bridge (Node.js + whatsapp-web.js, QR pairing) and Telegram bot, so you can reach Rafiq from your phone |
| 📧 | **Email & tasks** | Gmail summarization and reply drafting; tasks aggregated from Notion, Google Calendar, and local files |
| 🔌 | **More integrations** | Notion, GitHub, Linear, Discord, Slack, Spotify, Tavily web search — each enabled only when its key is set |
| 🐳 | **Two ways to run** | Public Docker images (no clone needed) or a one-command Conda installer with pinned lock files |
| 🔐 | **Self-hosted by design** | Your keys, your data, your machine. Secrets live in `.env` and are excluded from images by a strict `.dockerignore` |

---

## 🚀 Quick Start

Pick one path. **Docker is the easy path** and does not need a source checkout; **Conda** is for running from a clone.

| | 🐳 Docker | 🐍 Conda |
|---|---|---|
| Needs | Docker Engine/Desktop + Compose v2 | Miniconda/Anaconda + this repo |
| Python | 3.11 (inside the image) | 3.11 (env named `rafiq`) |
| Source | Public images on Docker Hub | `requirements/environment.yml` + pinned lock files |
| Data | Docker named volumes | `./data`, `./logs`, `./outputs` |

### Option A — Docker (recommended)

Download `install.sh` from this repo (or clone it), then:

```bash
bash install.sh --docker
```

That pulls the public image, creates `.env` if missing, starts the API, waits for the health check, and prints the URL: <http://localhost:8000>. No Docker Hub login is needed to pull.

Prefer plain Compose?

```bash
cp .env.example .env        # add at least one AI provider key
docker compose up -d
docker compose ps           # api should become (healthy)
curl http://localhost:8000/api/health
```

Useful variants:

```bash
bash install.sh --docker --with-whatsapp   # + WhatsApp bridge (scan QR from logs)
bash install.sh --docker --tag full        # + Playwright Chromium image
docker compose --profile telegram up -d    # + Telegram polling
docker compose --profile workers up -d     # + Celery worker + Flower
docker compose --profile full up -d        # + MySQL + Redis + Chroma
docker compose down                        # stop; data volumes are kept
```

The default run is self-contained: **SQLite + local Chroma** in the `rafiq-data` volume. Redis, MySQL, and a standalone Chroma server are opt-in profiles.

### Option B — Conda (from a checkout)

```bash
git clone https://github.com/BN-Nasser/Rafiq-AI-Assistant.git
cd Rafiq-AI-Assistant
bash install.sh --conda            # creates env "rafiq", installs, starts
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

`requirements/environment.yml` also provides ffmpeg, tesseract, poppler, and Node.js (for the WhatsApp bridge) from conda-forge, so no `sudo apt` step is needed. Playwright's Chromium binary is separate:

```bash
python -m playwright install chromium
```

> The first Conda run starts a setup wizard that writes local config (`config/config.json`, `config/envs/*.env`). Those files are gitignored and excluded from Docker images.

Installer flags worth knowing: `--core-only`, `--with-whatsapp`, `--tag`, `--no-run`, `--check` (report state, change nothing), and `--dry-run` (print every command, run none). Re-running the installer is safe: it updates in place and never overwrites an existing `.env`.

---

## 🐳 Docker Images

Images are **public** on Docker Hub and published by the release workflow in this repo (`.github/workflows/docker-publish.yml`) on version tags / manual dispatch, after build + smoke tests pass.

| Image | Tags | What it is |
|---|---|---|
| [`bnnasser/rafiq-ai-assistant`](https://hub.docker.com/r/bnnasser/rafiq-ai-assistant) | `latest`, `<version>` | API + agents. Multi-stage build, non-root user, healthcheck on `/api/health`, CPU-only Torch. Also reused as the Celery worker and Flower via a different command |
| [`bnnasser/rafiq-ai-assistant`](https://hub.docker.com/r/bnnasser/rafiq-ai-assistant) | `full`, `<version>-full` | Same image **plus Playwright Chromium** for computer-use / browser automation |
| [`bnnasser/rafiq-whatsapp-bridge`](https://hub.docker.com/r/bnnasser/rafiq-whatsapp-bridge) | `latest`, `<version>` | Node.js WhatsApp bridge (whatsapp-web.js). QR session persisted in a named volume — scan once |

### Compose profiles

| Command | Services |
|---|---|
| `docker compose up -d` | `api` only (SQLite + local Chroma) |
| `docker compose --profile whatsapp up -d` | `api` + WhatsApp bridge |
| `docker compose --profile telegram up -d` | `api` + Telegram polling (needs `TELEGRAM_BOT_TOKEN` + `TELEGRAM_ALLOWED_USERS`) |
| `docker compose --profile workers up -d` | `api` + Redis + Celery worker + Flower (`http://127.0.0.1:5555`) |
| `docker compose --profile full up -d` | `api` + MySQL + Redis + Chroma server |

Ports: API on `8000`; WhatsApp bridge status on `127.0.0.1:3001/status`, Flower on `127.0.0.1:5555`, and MySQL/Redis/Chroma are localhost-only when their profiles run. Data lives in named volumes (`rafiq-data`, `rafiq-logs`, `rafiq-outputs`, `whatsapp-session`, …), so `docker compose down` never deletes your memory.

Override the namespace/tag in `.env` with `RAFIQ_NAMESPACE` / `RAFIQ_TAG` if you publish your own builds.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Channels["📱 Channels"]
        WA["WhatsApp<br/>(Node bridge :3001)"]
        TG["Telegram bot"]
        UI["Web dashboard / API clients"]
    end

    subgraph Core["🤖 Rafiq core (Python 3.11)"]
        API["FastAPI service<br/>:8000 · /api/health"]
        GRAPH["LangGraph orchestration"]
        AGENTS["Agents<br/>memory · meetings · email<br/>computer use · code · tools"]
        WORKER["Celery worker + Flower<br/>(workers profile)"]
    end

    subgraph Memory["🧠 Memory & data"]
        CHROMA["ChromaDB<br/>long-term memory"]
        DB["SQLite (default)<br/>or MySQL (full profile)"]
        REDIS["Redis<br/>(workers / full)"]
    end

    subgraph External["🌐 External services (opt-in)"]
        LLM["LLM providers<br/>OpenAI · Anthropic<br/>Gemini · Groq · Ollama"]
        GOOGLE["Google Calendar / Meet<br/>Gmail"]
        ZOOM["Zoom API"]
        TOOLS["Notion · GitHub · Linear<br/>Discord · Slack · Spotify"]
    end

    WA --> API
    TG --> GRAPH
    UI --> API
    API --> GRAPH --> AGENTS
    AGENTS --> CHROMA
    AGENTS --> DB
    WORKER --> REDIS
    AGENTS --> LLM
    AGENTS --> GOOGLE
    AGENTS --> ZOOM
    AGENTS --> TOOLS
```

**Channels in Docker:** WhatsApp and Telegram are optional Compose profiles from the published images (`--profile whatsapp`, `--profile telegram`). Telegram is fail-closed: without `TELEGRAM_ALLOWED_USERS` all messages are ignored.

---

## 🔑 Your keys stay on your machine

Entering API keys is easy, and they never leave your computer:

1. Run the installer (`bash install.sh` or `install.ps1`). After choosing Docker or Conda, it optionally asks for your main keys — one AI provider key (OpenAI / Anthropic / Google / Groq), your WhatsApp owner number, and a Telegram bot token. **Input is hidden** while you type, **Enter skips** any step, and values you already filled in are never overwritten. Use `--no-prompt` (or `-NoPrompt` on Windows) to skip the questions entirely.
2. Prefer doing it yourself? Just edit the local `.env` file the installer creates (see `.env.example` for every option), then restart Rafiq.

Where the keys live — and where they never go:

- Keys are written **only** into your local `.env`, created with `chmod 600` (readable only by you).
- Docker Compose injects `.env` into the container **at runtime**; keys are never baked into the image.
- The GitHub repository and the public Docker Hub images contain **no keys**: `.env` and real `config/envs/*.env` files are covered by both `.gitignore` and `.dockerignore`, and the release smoke test **fails the publish** if a secret file is ever found inside the image.
- Never share your `.env` file, and never commit it — if you fork Rafiq, Git will ignore it automatically.

## ⚙️ Configuration

Copy `.env.example` to `.env` and fill in what you use. **Every key is optional**, but Rafiq needs at least one model: an API key below, or a local Ollama model. Leave a key empty to keep that feature off. **Never commit or share your real `.env`.**

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `GROQ_API_KEY` | AI providers — set at least one (or use local Ollama) |
| `TAVILY_API_KEY` | Web search |
| `API_TOKEN` | Optional. When set, every `/api/*` call must send it (`Authorization: Bearer …` or `X-API-Token`) |
| `WHATSAPP_OWNER_NUMBER` | Your number, digits only with country code — Rafiq only replies to it |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_ALLOWED_USERS` | Telegram bot + allowlist |
| `NOTION_API_KEY` / `NOTION_DATABASE_ID` | Notion integration |
| `GITHUB_TOKEN` / `LINEAR_API_KEY` | GitHub / Linear integrations |
| `DISCORD_BOT_TOKEN` / `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` | Discord / Slack channels |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | Spotify integration |
| `ZOOM_ACCOUNT_ID` / `ZOOM_CLIENT_ID` / `ZOOM_CLIENT_SECRET` | Zoom meeting notes (Server-to-Server OAuth) |
| `RAFIQ_NAMESPACE` / `RAFIQ_TAG` | Docker image namespace/tag overrides (default `bnnasser` / `latest`) |
| `MYSQL_ROOT_PASSWORD` / `DATABASE_URL` | Only for `--profile full` (MySQL instead of SQLite) |

<details>
<summary>More optional variables</summary>

| Variable | Purpose |
|---|---|
| `CHROMA_DB_PATH` / `CHROMA_COLLECTION_NAME` | Local Chroma storage location / collection (defaults are fine) |
| `OWNER_KEYWORDS` | Extra name keywords that boost a memory's importance (comma-separated) |
| `WHATSAPP_API_URL` / `WHATSAPP_SERVICE_PORT` | WhatsApp bridge address/port (default `http://localhost:3001`) |
| `SPOTIFY_REDIRECT_URI` | Spotify OAuth callback (default `http://localhost:8000/api/spotify/callback`) |
| `MAX_UPLOAD_MB` | Upload size limit |

See `.env.example` in the repo root for the authoritative, commented list.

</details>

### WhatsApp pairing

```bash
bash install.sh --docker --with-whatsapp
docker compose logs -f whatsapp     # scan the QR code with WhatsApp
```

Set `WHATSAPP_OWNER_NUMBER` in `.env` first. The session is stored in the `whatsapp-session` volume, so you scan once. Bridge status: <http://127.0.0.1:3001/status>.

---

## 📂 Project Structure

```text
Rafiq-AI-Assistant/
├── agents/                  # Specialized agents (email, GitHub, services, tools, …)
├── api/                     # HTTP API layer
├── config/                  # Configuration + server entrypoint (local secrets gitignored)
├── database/                # Persistence layer
├── desktop_ui/              # Desktop UI (runs on your machine, not in Docker)
├── docs/                    # Documentation
├── graph/                   # LangGraph orchestration + main entrypoint (graph/main.py)
├── integrations/            # Channel adapters + WhatsApp bridge (integrations/whatsapp/)
├── services/                # Background services
├── tests/                   # pytest suite
├── ui/                      # Web dashboard
├── utils/                   # Shared utilities
├── scripts/                 # run / run.bat / task launchers, check_install.py
├── install.sh / install.ps1 # One-command installer (Conda or Docker)
├── docker-compose.yml       # api + whatsapp / workers / full profiles
├── requirements/            # Bounded deps, pinned locks, Conda environment.yml
└── pyproject.toml           # pytest configuration
```

---

## 🧪 Development

```bash
conda activate rafiq
pip install -r requirements/dev.txt   # pytest
pytest
python scripts/check_install.py --full   # import smoke test
```

Dependencies are managed with bounded ranges plus **pinned lock files** for reproducibility:

| File | What it is |
|---|---|
| `requirements/base.txt` | Core direct dependencies (bounded) |
| `requirements/extra.txt` | Optional feature packs; host-only packages carry platform markers |
| `requirements/dev.txt` | Test dependencies |
| `requirements/full.lock.txt` | Full pinned resolution — what the installer installs |
| `requirements/core.lock.txt` | Pinned core-only resolution |
| `requirements/docker.lock.txt` | Pinned Linux resolution, CPU-only Torch — what the image installs |

Regeneration commands (with [uv](https://docs.astral.sh/uv/)) are documented in `docs/SETUP.md`.

Releases: pushing a `v*` tag (or dispatching the workflow with publish enabled) builds both images, runs smoke tests — including a check that **no secret files exist inside the image** — and only then publishes to Docker Hub.

---

## 🔐 Security Notes

- **Secrets never enter the image.** `.env`, `config/config.json`, `config/envs/*.env`, and WhatsApp session files are excluded by `.dockerignore`, and the release workflow fails if any of them is found inside the built image.
- **Images are public.** Anyone can pull and inspect them — that's intended for easy installation, and it's exactly why no credentials are baked in. Your keys only ever live in your own `.env`.
- The container runs as a **non-root user**, internal service ports are **localhost-only**, and you can lock the API down with `API_TOKEN`.
- WhatsApp replies are restricted to `WHATSAPP_OWNER_NUMBER`; Telegram to `TELEGRAM_ALLOWED_USERS`. Set both before exposing any channel.

---

## ❓ FAQ

<details>
<summary><b>Do I need a Docker Hub account?</b></summary>

No. The images are public — `docker compose up -d` or `bash install.sh --docker` pulls them without login.

</details>

<details>
<summary><b>Which tag should I use, <code>latest</code> or <code>full</code>?</b></summary>

`latest` for the API, agents, memory, and integrations. `full` adds Playwright Chromium, needed for computer-use / browser automation inside Docker. It is larger; everything else is identical.

</details>

<details>
<summary><b>Where is my data? Will <code>docker compose down</code> delete my memory?</b></summary>

No. Memory and data live in named volumes (`rafiq-data`, `whatsapp-session`, …). `down` stops containers and keeps volumes; only `docker compose down -v` deletes them.

</details>

<details>
<summary><b>Can I run Rafiq without any cloud API key?</b></summary>

Yes — point it at a local Ollama model. Cloud keys are optional and per-feature.

</details>

<details>
<summary><b>Does Telegram run in Docker?</b></summary>

Not in the default `api` service today — Telegram polling runs from the full local entrypoint (`python graph/main.py`) on the Conda path. WhatsApp does have its own Docker profile. <!-- TODO(maintainer): update if a Telegram compose service is added. -->

</details>

<details>
<summary><b>How do I update?</b></summary>

Docker: `docker compose pull && docker compose up -d`. Conda: re-run `bash install.sh --conda` — it updates in place and preserves your `.env`.

</details>

---

## 🗺️ Roadmap

- [x] Persistent memory (ChromaDB)
- [x] Zoom + Google Calendar / Meet integration
- [x] Browser automation (Playwright computer use)
- [x] WhatsApp & Telegram channels
- [x] Public Docker images + one-command installer (Conda / Docker)
- [ ] Telegram as a first-class Docker Compose service
- [ ] Microsoft Teams native API support
- [ ] Advanced voice synthesis (Edge TTS)
- <!-- TODO(maintainer): confirm/extend this roadmap; items above are carried from the previous README. -->

## 🤝 Contributing

Issues and pull requests are welcome. <!-- TODO(maintainer): add contribution guidelines / code of conduct links if desired; see docs/CODE_STYLE.md in the repo. --> Please never include real API keys, `.env` files, or WhatsApp session data in issues, commits, or screenshots.

---

## 🇪🇬 بالعربي

**رفيق** مساعد ذكي شخصي متعدد الوكلاء، بيشتغل على جهازك أو سيرفرك، وبيجمع في مكان واحد: ذاكرة طويلة المدى بـ ChromaDB، إدارة اجتماعات Zoom وGoogle Calendar، تحكم في المتصفح بـ Playwright، قراءة ملفات PDF وWord وExcel، وتواصل عن طريق WhatsApp وTelegram، وتكاملات مع Gmail وNotion وغيرها.

**التشغيل السريع:**

- **Docker (الأسهل، من غير ما تنزّل الكود):** `bash install.sh --docker` — بينزّل الصورة العامة من Docker Hub، وبيشغّل الخدمة على <http://localhost:8000>.
- **Conda (من نسخة الكود):** `bash install.sh --conda` — بيعمل بيئة اسمها `rafiq` على Python 3.11 وبيثبّت كل المكتبات من ملفات مقفولة الإصدارات وبيشغّل المشروع.
- **WhatsApp:** شغّل `bash install.sh --docker --with-whatsapp` وامسح كود QR من اللوجز مرة واحدة بس، والجلسة بتتحفظ.
- **المفاتيح:** انسخ `.env.example` إلى `.env` وحط مفتاح مزوّد ذكاء اصطناعي واحد على الأقل (OpenAI أو Anthropic أو Gemini أو Groq) أو شغّل نموذج محلي بـ Ollama. ما ترفعش ملف `.env` الحقيقي على GitHub أبدًا.

ملحوظة صريحة: Telegram حاليًا بيشتغل من التشغيل المحلي الكامل (`python graph/main.py`)، مش جوه خدمة Docker الافتراضية. الصور على Docker Hub عامة، فأي حد يقدر ينزّلها ويفحصها، وعشان كده مفيهاش أي مفاتيح أو أسرار — مفاتيحك بتفضل عندك في `.env` بس.

---

## License

Licensed under the [Apache License 2.0](LICENSE). You may use, modify, and distribute Rafiq, including commercially, provided you retain the license and copyright notices and state significant changes. The license includes an express patent grant and does not grant rights to use the Rafiq name or logo as a trademark.

<div align="center">

**Rafiq AI Assistant — the companion that grows with you.**
**رفيق — اللي بيكبر معاك.**

</div>

## Architecture & roadmap

- [Architecture](docs/ARCHITECTURE.md) — layers, core policy/tool/observability design
- [Premium roadmap](docs/PREMIUM_ROADMAP.md) — phased plan with exit criteria
- Since 1.1.0 the premium `core/` layer is wired into runtime: tool
  calls pass the approval policy (destructive actions need explicit
  approval), requests carry trace ids, `/api/health` aggregates
  honestly, proactive checks are opt-in (`RAFIQ_PROACTIVE=1`).
- [Changelog](CHANGELOG.md) · [Token rotation](docs/TOKEN_ROTATION.md) · [Dependency audit](docs/DEPENDENCY_AUDIT.md)
