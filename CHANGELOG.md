# Changelog

## 1.1.1 — 2026-12-25
- LangGraph updated to 1.3.6 (checkpoint 4.4.2) in bounded
  requirements and all lock files, with an offline durability test:
  a checkpointed run pauses for human approval and resumes cleanly
  after the graph is rebuilt.
- Repo root decluttered from 25 files to 12: requirements and Conda
  environment moved to `requirements/`, setup/style/project docs to
  `docs/`, launchers to `scripts/` (`scripts/run`, `scripts/task`
  instead of `./run`, `./task`), and `pytest.ini` replaced by
  `pyproject.toml`. All Dockerfile, installer, README and test
  references updated; offline tests pass.

## 1.1.0 — 2026-12-22
- Phase 1 wiring: MCP tool execution passes core approval policy
  (destructive actions blocked without approval), structured request
  logging with X-Trace-Id, honest /api/health aggregation, retry +
  circuit breaker on WhatsApp bridge check, opt-in proactive checks
  (RAFIQ_PROACTIVE=1, quiet hours + dedupe).
- Premium core layer (`core/`): approval policy (always-allow except
  deletion), tool registry with risk/schemas, structured logging with
  trace ids and secret redaction, retry/circuit-breaker, proactive
  planner, honest health aggregation; unit + behavior-eval tests.
- Telegram runs in Docker as an optional Compose profile.
- WhatsApp bridge: committed `package-lock.json`, `npm ci` builds.
- Compose: healthchecks for worker/flower/telegram, log rotation.
- `:full` image: cache cleanup to reduce size.
- Docs: architecture, premium roadmap, token rotation, dependency
  audit, screenshot guide.

## 1.0.0 — 2026-12-22
- First public release: premium README + SVG icon, Apache-2.0.
- Conda/Docker installer with masked API-key prompts (keys stay in
  local `.env` only).
- Public Docker Hub images with premium overviews, verified before
  any push: `bnnasser/rafiq-ai-assistant` (`latest`, `1.0.0`, `full`,
  `1.0.0-full`) and `bnnasser/rafiq-whatsapp-bridge` (`latest`,
  `1.0.0`).
- Bounded requirements + pinned locks (core/full/docker, CPU Torch).
