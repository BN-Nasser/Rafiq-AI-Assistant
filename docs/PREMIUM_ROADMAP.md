# Rafiq Premium Roadmap

Goal: Rafiq works like a premium personal agent (Muse-class or
better) — remembers, acts with clear permissions, is proactive
without spam, recovers from failures, and is honest about state.

## Done (this pass)

- Core layer: approvals policy (always-allow except deletion), tool
  registry with risk/schemas, structured logging + trace ids + secret
  redaction, retry/circuit-breaker, proactive planner (quiet hours,
  dedupe), honest health aggregation — all unit-tested, plus
  agent-behavior eval cases.
- Telegram as an optional Compose profile from the same image.
- WhatsApp bridge lockfile + `npm ci`; compose healthchecks + log
  rotation; `:full` image cache cleanup.
- CI: core/compose tests gate publishing; multi-arch (amd64+arm64)
  publish; GitHub Releases on `v*` tags with CHANGELOG notes.
  (Workflow files are applied via the GitHub web UI — see PR notes.)

## Phase 1 — Wire core into runtime (done in 1.1.0)
- MCP tool execution (`services/mcp/server.py`, the graph's tool path)
  passes the core approval policy: declared risk per tool, argument
  keywords only raise risk, destructive actions return
  `needs_approval` and never execute without explicit approval
  (tested in `tests/test_core_wiring_offline.py`).
- Structured JSON request logging with trace id (`X-Trace-Id`) in the
  API server; honest `/api/health` aggregation via `core/health.py`;
  retry + circuit breaker on the WhatsApp bridge health check;
  opt-in proactive checks (`RAFIQ_PROACTIVE=1`) on APScheduler with
  quiet hours + dedupe.
- Remaining: approval prompts UI in web/Telegram/WhatsApp
  (allow-once / always-allow / deny) and trace propagation into
  workers/bridges — carried into Phase 5/6.

## Phase 2 — Memory quality
- Memory write policy: store preferences/decisions/commitments, not
  chatter; dedupe + decay; user-visible memory page with edit/forget.
- Recall evals: fixed question set over seeded memory, scored in CI.
- Exit: recall eval ≥ agreed threshold; forget actually deletes.

## Phase 3 — Connectors
- First-class connectors (Gmail, Calendar, Drive, GitHub, Notion)
  with per-connector permission scopes and status in `/api/health`.
- Exit: each connector shows connected/degraded honestly; revoked
  access degrades gracefully, never crashes the agent.

## Phase 4 — Proactivity
- Morning briefing + evening review via `core/scheduler.py` planner
  on the existing cron service; quiet hours respected; one-tap
  snooze/disable per check.
- Exit: a week of briefings with zero quiet-hour violations.

## Phase 5 — UX polish
- Arabic-first (Egyptian dialect) responses, consistent cards/status,
  real screenshots in README, desktop + mobile parity for approvals
  and memory.
- Exit: screenshots from the real UI in README; approval flow usable
  from phone.

## Phase 6 — Reliability & evals
- Golden-task eval suite (multi-step tasks with mocked tools) gating
  releases; chaos checks (bridge down, LLM timeout, disk full).
- Exit: release blocked on eval regression; failures surface as
  fixed, honest sentences — never raw exceptions.
