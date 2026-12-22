# Rafiq AI Assistant

**Your multi-agent Agentic OS — memory, meetings, messaging, and computer use in one self-hosted assistant.**

Rafiq is a self-hosted, multi-agent AI assistant built around LangGraph orchestration and long-term ChromaDB memory. Specialized agents handle memory, meetings (Zoom + Google Calendar), email, document intelligence, computer/browser use, and messaging channels — behind one API on port `8000`.

You bring your own model keys (OpenAI, Anthropic, Google Gemini, Groq — or a local Ollama model). Your data stays in your own Docker volumes. Every integration is opt-in through environment variables.

Source, full documentation, and issues: https://github.com/BN-Nasser/Rafiq-AI-Assistant

> Tags are published by the project's release workflow after build and smoke tests pass, including a check that no secret files exist inside the image.

## Tags

| Tag | Description |
|---|---|
| `latest` | API + agents. Multi-stage build, non-root user, CPU-only Torch, healthcheck on `/api/health` |
| `<version>` | Pinned release of the same image (recommended for production) |
| `full` | Same as `latest` **plus Playwright Chromium** for computer-use / browser automation (larger image) |
| `<version>-full` | Pinned release of the `full` variant |

This image is also reused as the Celery worker and Flower monitor (different command) in the project's Compose `workers` profile.

Companion image: [`bnnasser/rafiq-whatsapp-bridge`](https://hub.docker.com/r/bnnasser/rafiq-whatsapp-bridge) — the Node.js WhatsApp bridge (QR pairing, session in a named volume).

## Quick start

The easiest path is the project's installer / Compose file from the GitHub repo, which wires up volumes, healthchecks, and optional profiles (WhatsApp, workers, MySQL/Redis/Chroma):

```bash
git clone https://github.com/BN-Nasser/Rafiq-AI-Assistant.git
cd Rafiq-AI-Assistant
cp .env.example .env        # add at least one AI provider key
docker compose up -d
curl http://localhost:8000/api/health
```

No Docker Hub login is needed — the image is public.

### Plain `docker run`

```bash
docker run -d --name rafiq \
  -p 8000:8000 \
  --env-file .env \
  -v rafiq-data:/app/data \
  -v rafiq-logs:/app/logs \
  -v rafiq-outputs:/app/outputs \
  bnnasser/rafiq-ai-assistant:latest
```

For browser automation / computer use, use the `full` tag instead:

```bash
docker pull bnnasser/rafiq-ai-assistant:full
```

### Compose snippet

```yaml
services:
  api:
    image: bnnasser/rafiq-ai-assistant:latest
    restart: unless-stopped
    env_file:
      - path: .env
        required: false
    ports:
      - "8000:8000"
    volumes:
      - rafiq-data:/app/data
      - rafiq-logs:/app/logs
      - rafiq-outputs:/app/outputs

volumes:
  rafiq-data:
  rafiq-logs:
  rafiq-outputs:
```

The default run is self-contained: SQLite + local Chroma in the `rafiq-data` volume. MySQL, Redis, and a standalone Chroma server are opt-in Compose profiles in the repo.

## Your keys stay on your machine

The installer (`bash install.sh` / `install.ps1` from the GitHub repo) optionally asks for your main keys with **hidden input** — one AI provider key, your WhatsApp owner number, a Telegram bot token; Enter skips, `--no-prompt` disables the questions. Or edit the local `.env` yourself.

Keys are written **only** into your local `.env` (`chmod 600`). Compose injects it at runtime; nothing is baked into this image. The repository and these public images contain no keys: `.env` is gitignored and dockerignored, and the release smoke test fails if a secret file is ever found inside the image. Never share or commit your `.env`.

## Configuration

Copy `.env.example` from the repo to `.env`. Every key is optional, but Rafiq needs at least one model: an API key below, or a local Ollama model. Leave a key empty to keep that feature off. Never commit or share your real `.env`.

| Variable | Purpose |
|---|---|
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` / `GROQ_API_KEY` | AI providers — set at least one (or use local Ollama) |
| `TAVILY_API_KEY` | Web search |
| `API_TOKEN` | Optional. When set, every `/api/*` call must send it (`Authorization: Bearer …` or `X-API-Token`) |
| `WHATSAPP_OWNER_NUMBER` | Your number, digits only with country code — Rafiq only replies to it |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_ALLOWED_USERS` | Telegram bot + allowlist (see note below) |
| `NOTION_API_KEY` / `NOTION_DATABASE_ID` | Notion integration |
| `GITHUB_TOKEN` / `LINEAR_API_KEY` | GitHub / Linear integrations |
| `DISCORD_BOT_TOKEN` / `SLACK_BOT_TOKEN` / `SLACK_APP_TOKEN` | Discord / Slack channels |
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | Spotify integration |
| `ZOOM_ACCOUNT_ID` / `ZOOM_CLIENT_ID` / `ZOOM_CLIENT_SECRET` | Zoom meeting notes (Server-to-Server OAuth) |
| `MYSQL_ROOT_PASSWORD` / `DATABASE_URL` | Only for the Compose `full` profile (MySQL instead of SQLite) |

See `.env.example` in the repo for the authoritative, commented list.

## Ports, volumes, health

| Item | Value |
|---|---|
| API port | `8000` |
| Health endpoint | `GET /api/health` (image healthcheck included) |
| `/app/data` | Memory (Chroma), SQLite database, app data — **back this volume up** |
| `/app/logs` | Logs |
| `/app/outputs` | Generated files/reports |
| User | Non-root (uid 10001) |
| Python | 3.11 |

`docker compose down` keeps your volumes; only `down -v` deletes them.

## WhatsApp & Telegram notes

- **WhatsApp** runs as the companion bridge image via the Compose `whatsapp` profile: `docker compose --profile whatsapp up -d`, then scan the QR code from `docker compose logs -f whatsapp` once. The session persists in the `whatsapp-session` volume. Set `WHATSAPP_OWNER_NUMBER` first.
- **Telegram** polling does not run inside this image's default API service today; it runs from the full local entrypoint (`python graph/main.py`) on the Conda/source path. See the GitHub README for details.

## Security

- This image is **public**: anyone can pull and inspect it. That is intended for easy installation — and exactly why **no credentials are baked in**. Secrets (`.env`, local config, WhatsApp session files) are excluded at build time, and the release workflow fails if any secret file is found inside the image.
- Your keys live only in your own `.env`, passed at runtime.
- The container runs as a non-root user. Set `API_TOKEN` before exposing the API beyond localhost, and set the WhatsApp/Telegram allowlists before enabling those channels.

## Updating

```bash
docker compose pull
docker compose up -d
```

Pin a `<version>` tag instead of `latest` if you want controlled upgrades.

## License

Apache License 2.0 — see the [LICENSE](https://github.com/BN-Nasser/Rafiq-AI-Assistant/blob/main/LICENSE) file in the GitHub repository.
