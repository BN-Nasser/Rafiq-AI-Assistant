# Rafiq Architecture

Rafiq is a self-hosted personal agent. The premium bar: it should feel
like a careful chief-of-staff — persistent memory, clear tool
permissions, proactive but never spammy, honest about failures, and
observable when something breaks.

## Layers

| Layer | Where | Responsibility |
|---|---|---|
| Channels | `integrations/` (WhatsApp bridge, Telegram, gateway), `desktop_ui/`, web UI | Reach the user; no business logic |
| API | `config/server.py`, `api/`, `config/routes/` | HTTP surface, auth, health |
| Orchestration | `graph/` (LangGraph pipeline, router) | Plan, route to agents, keep state |
| Agents | `agents/*_agent/` | Specialist capabilities (memory, email, meetings, code, computer use…) |
| Tools | `agents/tools/`, `services/mcp/` | Callable actions with declared risk |
| **Core** | `core/` | Pure, dependency-free policy/runtime primitives (below) |
| Memory | `agents/memory_agent/`, `services/memory/`, ChromaDB | Long-term recall, preferences, decisions |
| Workers | `workers/` (Celery), `agents/services/cron_scheduler.py` | Background + scheduled work |
| Observability | `utils/trace.py`, `utils/logger.py`, `core/observability.py` | Traces, structured logs, health |

## Core layer (`core/`)

Pure logic, no I/O, fully unit-tested (`tests/test_core_*.py`), wired
into runtime since 1.1.0: MCP tool calls pass the approval policy,
API requests carry trace ids, `/api/health` aggregates via core,
proactive checks are opt-in (`RAFIQ_PROACTIVE=1`):

- `core/approvals.py` — risk classification + approval policy.
  Standing rule: **always-allow ordinary work and external sends;
  deletions/destructive actions always ask.** Declared tool risk can
  be raised by keywords, never lowered.
- `core/tools.py` — tool registry: every tool declares name,
  description, risk, and parameter schema; `run()` refuses
  ASK/DENY tools so callers prompt instead of executing.
- `core/observability.py` — JSON log lines with trace ids; secret-like
  fields redacted by key name; message bodies are never logged.
- `core/retry.py` — exponential backoff with jitter (never retries
  non-idempotent actions) + circuit breaker for flaky externals.
- `core/scheduler.py` — proactive-check planning: named checks, quiet
  hours, per-day dedupe. Execution stays with the existing
  APScheduler cron service.
- `core/health.py` — honest health aggregation: overall status is the
  worst component; `unknown` never upgrades to `healthy`.

## Data & secrets

- Keys live only in local `.env` (chmod 600), injected at runtime.
- `.dockerignore`/`.gitignore` exclude `.env`, real config, WhatsApp
  session, credential files; the publish workflow fails if a secret
  file is found inside an image, and no image is pushed before its
  premium Docker Hub overview is set and verified.
- Memory/data in named Docker volumes; `docker compose down` never
  deletes them.

## Deployment

Two public images: `bnnasser/rafiq-ai-assistant` (`latest`, `:full`
with Playwright Chromium) reused for api/telegram/worker/flower, and
`bnnasser/rafiq-whatsapp-bridge`. Compose profiles: default (api),
`telegram`, `whatsapp`, `workers`, `full` (MySQL/Redis/Chroma).
