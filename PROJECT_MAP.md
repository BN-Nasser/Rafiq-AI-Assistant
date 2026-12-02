# Rafiq AI Assistant: Project Map

One page to find anything. Read top to bottom once, then use it as an index.
Status labels: **REAL** = read in the code. **NOT RUN** = nothing here was executed.
Items marked **candidate, pending** are only suggestions. Nothing has been removed.

## 1. The five layers

```
 1 START & SETUP  ->  2 FLOW  ->  3 AGENTS  ->  4 TOOLS & SERVICES  ->  5 CONFIG & MODELS
 (how it boots)      (graph)     (who works)   (what they use)          (settings, LLMs)
```

| Layer | Folders / files | What lives here |
|---|---|---|
| 1 Start & setup | `run`, `run.bat`, `graph/main.py`, `graph/rafiq.py`, `graph/setup.py`, `graph/task.py` | `main.py` boots the API server, Telegram polling and the email monitor. `rafiq.py` is the start/stop/status tool. `setup.py` is the first-time wizard. `task.py` is the task-plan CLI. |
| 2 Flow | `graph/pipeline.py`, `graph/nodes.py`, `graph/state.py`, `graph/state_factory.py`, `graph/agent_types/` | The LangGraph state machine. `pipeline.py` wires nodes. `nodes.py` holds one wrapper function per node (including `chat_node`). `state.py` is the shared `GraphState`. |
| 3 Agents | `agents/<name>_agent/` (15 folders) | Each agent is `agent.py` (entry) + `core.py` (logic) + `tools/` (helpers). See section 3. |
| 4 Tools & services | `agents/tools/`, `agents/services/`, `services/` | Three places hold tools today (see section 4). |
| 5 Config & models | `config/`, `utils/` | Settings, model routing, fallback, diagnostics, `config/server.py` (FastAPI app). |

Outside the layers: `api/` (HTTP routes), `integrations/` (Telegram, WhatsApp, gateway), `database/` (SQLAlchemy models), `ui/` and `desktop_ui/` (front ends), `tests/`.

## 2. How one request flows (REAL, from `graph/pipeline.py`)

1. `parallel_init`: runs `memory_recall` and `skill_retrieval` at the same time.
2. `router`: picks a **block** (chat, email, meeting, file_intelligence, code_execution, ...).
3. `route_after_router` maps the block to one agent node.
4. The agent node runs. Two chains exist: scout (`scout_setup -> search -> filter -> report`) and briefing (`task_aggregator -> briefing`).
5. Every path ends with `skill_extraction -> memory_store -> END`.

See `docs/AI_ARCHITECTURE.md` for the diagram and the AI parts in detail.

## 3. Agents (layer 3)

| Agent folder | Job | Notes |
|---|---|---|
| `router_agent` | Decides which block handles the message | rules first, LLM second, then overrides |
| `memory_agent` | Long-term memory (ChromaDB), user profile, conversation store | split into mixins under `tools/` |
| `email_agent` | Inbox summary, drafts, replies | `core.py` is 1470 lines (optional split later) |
| `meeting_agent` | Zoom / Meet / Jitsi meetings, notes, action items | `core.py` is 1470 lines (optional split later) |
| `file_agent` | Reads PDF/Word/Excel/audio/video, EDA | vendored RAGFlow DeepDoc under `tools/libs/` |
| `code_agent` | Writes and runs code in a sandbox | uses `services/execution` backends |
| `computer_use_agent` | Browser, mouse, keyboard, screenshots | planner + verifier |
| `scout_agent` | Finds and summarizes news and articles | many source tools |
| `briefing_agent` | Daily briefing | fed by `agents/tools/tasks/aggregator.py` |
| `presentation_agent` | Slides via Marp / Reveal | |
| `github_agent` | GitHub through MCP | has a safety layer (`safety.py`) |
| `task_agent` | Task plans | uses `agents/services/task_runner/` |
| `skill_agent` | Stores and retrieves learned skills | |
| `chat` | **No folder.** Chat logic is `chat_node` in `graph/nodes.py` | |

## 4. Tools and services (layer 4): three locations

| Location | Holds |
|---|---|
| `agents/tools/` | Shared tools: google calendar, jitsi bot, notion, report writers, spotify, tasks aggregator, voice (stt/tts), web search, zoom, system tools |
| `agents/services/` | `task_runner/` (classifier, engine, tracker, notifier) and `cron_scheduler.py` |
| `services/` | Execution backends (Local, Docker, SSH), memory helpers, messaging gateway, MCP server, small experimental services |

Why three: they grew at different times. Merging them is a later, import-checked step.

## 5. Config and models (layer 5)

- `config/settings.py` picks the default provider (Qwen) and builds the LLM client.
- `config/config.example.json` and the profile loader in `config/config.py` can point to another provider (Gemini). **Two defaults exist; they should be unified.**
- `config/server.py` (1560 lines) is the FastAPI app: routes, gateway endpoints, static UI mount.
- `utils/model_router.py` wraps an LLM with retries. `utils/model_fallback.py` has `invoke_with_fallback` with cooldowns (not called by that name anywhere yet).
- `utils/loop_detector.py` (`ToolLoopDetector`), `utils/diagnostics.py` (`RequestTracer`, `enforce_budget`), `utils/compactor.py` (conversation compaction) are the guard rails.
- `utils/capabilities.py` reports what the machine can do. The router calls `_validate_capabilities`, which **returns the decision unchanged** today (not enforced).

## 6. Integrations and API

- `integrations/gateway/`: `RafiqGateway`, unified message protocol, sessions, DM pairing, rate limiter (`security.py`).
- `integrations/channel_adapter.py`, `channel_manager.py`, `new_channels.py` (Discord, Slack), `telegram/sender.py`, `whatsapp/*.js` (Node bridge).
- `api/routes/*.py`: email, execution, file, integration, meeting, memory, system, webhooks, whatsapp.

## 7. Front ends (kept separate, logic untouched)

- `ui/`: web UI served by `config/server.py` (vanilla JS + CSS, a few JSX flows).
- `desktop_ui/`: Electron shell with a 3D companion (Three.js, GLB models).

## 8. Candidates for removal: candidate, pending (nothing removed)

Each one needs the owner's per-item OK. Recommendations are only advice.

| # | Item | Why it is a candidate | Advice |
|---|---|---|---|
| R1 | `services/voice/lip_sync.py` | no static reference found (grep, REAL) | pending |
| R2 | `services/multimedia/video_engine.py` | no static reference found (grep, REAL) | pending |
| R3 | `services/monitoring/observability.py` | no static reference found (grep, REAL) | wire in, do not delete |
| R4 | `services/scheduler/nl_scheduler.py` | no static reference found, but it matches the reminders feature | keep |
| R5 | `utils/tools_registry.py` | no static reference found (grep, REAL) | pending |
| R6 | `ui/debug_ui.py` | no static reference found (grep, REAL) | pending |
| R7 | `graph/agent_types/` loop, orchestrator, sequential | defined but never imported (`base.py` is used, these three are not) | pending |
| R8 | `desktop_ui/` yeti debug scripts | debug scripts | pending |
| R9 | `tests/test_dom*.js` | ad-hoc DOM probes | pending |
| R10 | deepdoc resume parser, README_zh / README_tr | unused vendored parts | pending |

## 9. Known issues (REAL, read in code)

- Fixed on this branch: stale import `agents.task_runner.engine` in `graph/task.py` and `config/server.py` (real path: `agents.services.task_runner.engine`).
- `_validate_capabilities` in `agents/router_agent/core.py` does not enforce anything.
- Two default model providers (see section 5).
- The May report `tests/TEST_REPORT.md` shows 6 of 16 tests passing. Tests were NOT RUN for this work.

## Vendored RAGFlow code with unresolved imports (inactive, not changed)

A static scan (REAL, not executed) found 26 imports in vendored RAGFlow files whose target modules are not in this repo
(`api.db.services.*`, `api.db.joint_services.*`, and some `agents.libs.common.*` such as `config_utils`, `connection_utils`,
`parser_config_utils`, `float_utils`, `tag_feature_utils`, `query_base`, `http_client`, `doc_store`).

Files: `rag_app/{table,picture,audio,presentation,paper,naive}.py`, `deepdoc/parser/figure_parser.py`, `deepdoc/parser/tcadp_parser.py`,
`deepdoc/vision/layout_recognizer.py` (`dla_cli`), `agents/libs/nlp/search.py`, `agents/libs/nlp/query.py`, `agents/libs/common/misc_utils.py`.

Status: vendored and inactive. The default `deepdoc.parser` and `deepdoc.vision` imports do not load them; they would only fail if those parsers were called.
No code was changed. Note: `agents/file_agent/libs` is a symlink to `tools/libs`, so a tool that skips symlinks reports many false "missing" imports.
