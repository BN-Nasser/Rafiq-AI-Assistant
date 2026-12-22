# Rafiq WhatsApp Bridge

**WhatsApp bridge for [Rafiq AI Assistant](https://hub.docker.com/r/bnnasser/rafiq-ai-assistant) — talk to your self-hosted multi-agent assistant from WhatsApp.**

A small Node.js service (whatsapp-web.js + Chromium) that pairs with your WhatsApp account by QR code and relays messages to/from the Rafiq API. The session is stored in a named volume, so you scan the QR code **once**.

Source, full documentation, and issues: https://github.com/BN-Nasser/Rafiq-AI-Assistant

> Tags are published by the project's release workflow after build and smoke tests pass. This image is a companion to `bnnasser/rafiq-ai-assistant` and is not useful on its own.

## Tags

| Tag | Description |
|---|---|
| `latest` | Current release of the bridge |
| `<version>` | Pinned release (recommended; match the `rafiq-ai-assistant` version) |

## Quick start (recommended: Compose profile)

Use the project's Compose file, which wires the bridge to the API correctly:

```bash
git clone https://github.com/BN-Nasser/Rafiq-AI-Assistant.git
cd Rafiq-AI-Assistant
cp .env.example .env        # set WHATSAPP_OWNER_NUMBER + an AI provider key
docker compose --profile whatsapp up -d
docker compose logs -f whatsapp     # scan the QR code with WhatsApp
```

Set `WHATSAPP_OWNER_NUMBER` in `.env` first (your number, digits only, with country code) — Rafiq only replies to that number.

Bridge status (localhost-only in the project Compose): `http://127.0.0.1:3001/status`

## Compose snippet

The bridge and the API currently address each other via `localhost` (API on `8000`, bridge on `3001`), so the bridge shares the API service's network namespace:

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
      - "127.0.0.1:3001:3001"   # bridge port, localhost-only
    volumes:
      - rafiq-data:/app/data
      - rafiq-logs:/app/logs
      - rafiq-outputs:/app/outputs

  whatsapp:
    image: bnnasser/rafiq-whatsapp-bridge:latest
    restart: unless-stopped
    network_mode: "service:api"
    depends_on:
      - api
    env_file:
      - path: .env
        required: false
    environment:
      - WHATSAPP_SERVICE_PORT=3001
    volumes:
      - whatsapp-session:/app/.wwebjs_auth
      - whatsapp-cache:/app/.wwebjs_cache
      - rafiq-data:/app/data

volumes:
  rafiq-data:
  rafiq-logs:
  rafiq-outputs:
  whatsapp-session:
  whatsapp-cache:
```

## Configuration

| Variable | Purpose |
|---|---|
| `WHATSAPP_OWNER_NUMBER` | **Required in practice.** Your number, digits only with country code — Rafiq only replies to it |
| `WHATSAPP_SERVICE_PORT` | Bridge port (default `3001`) |
| `API_TOKEN` | If set on the API, local tools calling it (including this gateway) must send it too |

See `.env.example` in the GitHub repo for the full list.

## Ports, volumes, health

| Item | Value |
|---|---|
| Bridge port | `3001` (keep it localhost-only; do not publish it publicly) |
| Status endpoint | `GET /status` |
| `/app/.wwebjs_auth` | WhatsApp session — **persist this volume**, or you will re-scan the QR code on every recreate |
| `/app/.wwebjs_cache` | WhatsApp web cache |
| Runtime | Node.js 22 + system Chromium |

## Security

- This image is **public** and contains no credentials or session data. Your WhatsApp session is created at runtime and lives only in your `whatsapp-session` volume — treat that volume like a logged-in device: back it up privately, never share it, and revoke it from WhatsApp's "Linked devices" if it ever leaks.
- Keep port `3001` bound to localhost (as in the snippet above).
- Always set `WHATSAPP_OWNER_NUMBER` so the assistant only responds to you.

## Updating

```bash
docker compose pull
docker compose --profile whatsapp up -d
```

Your session volume is preserved across updates, so no new QR scan is needed.

## License

Apache License 2.0 — see the [LICENSE](https://github.com/BN-Nasser/Rafiq-AI-Assistant/blob/main/LICENSE) file in the GitHub repository.
