# Rafiq: the AI part explained

For an AI engineer. Everything marked REAL was read in the code. Nothing was run (NOT RUN).

## 1. The idea in one paragraph
A message comes in from the UI, Telegram, WhatsApp or the API. A LangGraph state machine loads memory and skills, a **router** picks one **block**, one **agent node** does the work with its tools, then the system learns a skill and stores the turn in memory.

## 2. The graph (REAL, `graph/pipeline.py`)

```mermaid
flowchart TD
  IN([message]) --> PI[parallel_init<br/>memory_recall + skill_retrieval]
  PI --> R{router}
  R -->|chat| CHAT[chat_node]
  R -->|email| EM[email]
  R -->|meeting| ME[meeting]
  R -->|file_intelligence| FI[file]
  R -->|code_execution| CO[code]
  R -->|computer_use| CU[computer_use]
  R -->|github| GH[github]
  R -->|task_execution| TP[task_planner]
  R -->|daily_briefing| TA[task_aggregator] --> BR[briefing]
  R -->|topic_report / deep_report| SS[scout_setup] --> SE[scout_search] --> SF[scout_filter] --> SR[scout_report]
  R -->|spotify, wallet, swe_runner, mcp, gamification, presentation, dynamic| OTHER[other nodes]
  CHAT & EM & ME & FI & CO & CU & GH & TP & BR & SR & OTHER --> SK[skill_extraction]
  SK --> MS[memory_store] --> END([end])
```

Special edges: `email` can continue into the scout chain for a briefing, `file` can continue into scout (deep report) or `memory_op` (file analysis).

## 3. State (REAL, `graph/state.py`)
`GraphState` is the one dictionary every node reads and writes: user input, recalled memory, `selected_block`, uploaded files, the answer, and the capabilities of the machine. `graph/state_factory.py` builds the initial one.

## 4. Router (REAL, `agents/router_agent/`)
1. `tools/adapter.py` turns the raw input into a `StandardInput` (detects language).
2. `tools/rules.py` applies fast keyword rules first (Arabic is normalized).
3. `agent.py` asks an LLM when rules are not enough.
4. `core.py` applies overrides, then `_validate_capabilities` (**currently returns the decision unchanged**), then checks the block is in `VALID_BLOCKS`; if not, it falls back to `deep_report`.

## 5. Memory (REAL, `agents/memory_agent/`)
- Vector memory in ChromaDB (`utils/chromadb_singleton.py`, `tools/collections.py`).
- `memory_manager.py` is assembled from mixins: core, storage, recall, buffer, extraction, maintenance.
- `conversation_store.py` keeps turns in SQLite. `user_profile.py` and `fact_extractor.py` keep facts about the user.
- `document_rag.py` indexes uploaded documents. `utils/compactor.py` shrinks long buffers.

## 6. Models (REAL)
- `config/settings.py` builds the LLM client; default provider string is `qwen` (local, Ollama); `gemini` is the other documented choice.
- `utils/model_router.py` wraps an LLM (`SafeLLMWrapper`): strips unsupported kwargs, retries 3 times with backoff.
- `utils/model_fallback.py` has an ordered fallback chain with cooldowns. It exists but is not wired into the main call path by name.

## 7. Guard rails (REAL)
| Guard | File | What it does |
|---|---|---|
| Tool loop detection | `utils/loop_detector.py` | hashes tool calls and flags repeats |
| Request tracing and token budget | `utils/diagnostics.py` | `RequestTracer`, `enforce_budget` |
| GitHub safety | `agents/github_agent/safety.py` | checks user input and tool calls, asks confirmation |
| Execution sandbox | `services/execution/backends.py` | Local, Docker and SSH backends |
| Gateway security | `integrations/gateway/security.py` | DM pairing and rate limiting |

## 8. Where to read first
`graph/pipeline.py` -> `graph/nodes.py` (`chat_node`) -> `agents/router_agent/core.py` -> `agents/memory_agent/tools/memory_manager.py`.
