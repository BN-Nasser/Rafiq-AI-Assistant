# External Agent Integration

This directory contains copies of external repositories used by Rafiq. These are kept as physical copies to ensure stability and zero-dependency on external network during runtime.

## Integrated Repositories

### 1. Clean-Coder-AI
- **Path**: `external/clean-coder-ai`
- **Usage**: Used by `code_agent` for complex task breakdown and plan generation.
- **Integration**: Imported via `sys.path` in `agents/code_agent/core.py`.

### 2. Open-Schedule-Agent
- **Path**: `external/open-schedule-agent`
- **Usage**: Provides the SQLite database (`schedulebot.db`) and core logic for the `schedule_agent`.
- **Integration**: Database accessed directly; logic imported via `sys.path` in `agents/schedule_agent/core.py`.

### 3. Notion-Agents-SDK
- **Path**: `external/notion-agents-sdk`
- **Usage**: Underlies the Notion bridge logic (though currently bridged via Node.js in some parts).

## Maintenance
Do not modify files in this directory directly. If an update is needed, pull the latest from the respective upstream repositories and replace the contents here.
