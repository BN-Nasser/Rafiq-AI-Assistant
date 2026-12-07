# 🤖 Rafiq AI Assistant — The Next-Gen Agentic OS

<div align="center">
  <img src="https://img.shields.io/badge/Rafiq-V2.0-blue?style=for-the-badge&logo=ai" alt="Rafiq Version">
  <img src="https://img.shields.io/badge/Status-Production--Ready-green?style=for-the-badge" alt="Status">
  <img src="https://img.shields.io/badge/Powered%20By-LangGraph%20%26%20Gemini-orange?style=for-the-badge" alt="Tech">
</div>

---

## 🚀 Overview
**Rafiq** is an autonomous, multi-agent AI Operating System designed to be your permanent digital companion. Unlike traditional chatbots, Rafiq possesses long-term memory, can control your computer, manage your professional schedule via APIs, and build complex software projects from scratch with professional organization.

---

## ✨ Core Superpowers

### 🧠 Persistent Neural Memory
*   **Long-Term Recall:** Uses **ChromaDB** vector database to remember every project, preference, and conversation across sessions. Tell it once — it never forgets.
*   **Project Context:** Understands previous iterations of your work and builds upon them.

### 📅 Advanced Meeting & Calendar Management
*   **Zoom Native API:** Schedule Zoom meetings directly via API (Server-to-Server OAuth). Get join links and passwords instantly.
*   **Google Meet & Calendar Sync:** Create Google Meet sessions and automatically sync all meetings to your **Google Calendar** with native reminders.
*   **Time Awareness:** Understands natural language dates like "Tomorrow at 5 PM" or "Next Sunday".

### 💻 Computer Use & Browser Automation
*   **Autonomous Navigation:** Can open browsers, search the web, and interact with complex UIs (like Microsoft Teams) using Playwright.
*   **Quiet Attendance:** Can join meetings silently, mute mic/camera, and monitor sessions for you.

### 📄 File Intelligence & Reporting
*   **Document Parsing:** Reads and understands PDF, Word, and Excel files using the **RAGFlow DeepDoc** engine.
*   **Professional Reports:** Automatically generates beautifully formatted Word documents and structured reports from raw data.

### 🛠️ Developer Workspace & Code Execution
*   **Standardized Workspace:** All projects are isolated and organized in `~/Desktop/rafiq_test/`.
*   **Modular Architecture:** Builds full-stack projects with separate files for Databases, APIs, and Models.
*   **VS Code Integration:** Can launch VS Code on your new project directory automatically.

### 🔌 Unified Messaging & Integrations
Rafiq acts as a centralized hub, connecting to your favorite platforms through secure bridges:
*   **WhatsApp & Telegram:** Remote control your PC via chat. Rafiq can send you files, reports, and alerts directly to your phone using specialized Node.js and Python bridges.
*   **Gmail (Inbox Zero):** Native integration to summarize emails, draft replies, and prioritize important messages.
*   **Notion & Multi-Source Tasks:** Aggregates your to-do lists from Notion, Google Calendar, and Local files into a single unified task board.

---

## 🛠️ Tech Stack

| Category | Technology |
|-----------|-----------|
| **Orchestration** | LangGraph (DAG State Machine) |
| **Brain (LLM)** | Gemini 1.5 Pro, Qwen 2.5, Phi3 |
| **Memory** | ChromaDB (Vector Store) |
| **Automation** | Playwright (Browser Control) |
| **Integrations** | Zoom API, Google Calendar API, WhatsApp/Telegram Bridges |
| **Reporting** | python-docx, pandas, matplotlib |

---

## 📂 Project Structure

```bash
RAFIQ/
├── 🤖 agents/
│   ├── meeting_agent/     # Zoom, Meet, and Calendar orchestration
│   ├── computer_use/      # Browser automation (Playwright)
│   ├── code_agent/        # Code generation and workspace management
│   ├── memory_agent/      # Long-term recall via ChromaDB
│   └── tools/             # Native API wrappers (Zoom, Google, etc.)
├── ⚙️ config/
│   ├── settings.py        # Centralized configuration
│   └── envs/              # Secure credentials (OAuth/API Keys)
├── 🖥️ ui/
│   └── index.html         # Modern Control Center Dashboard
└── 📁 ~/Desktop/rafiq_test/ # Standardized Production Workspace
```

---

## 🚀 Quick Start

### 1. Installation
```bash
git clone https://github.com/BN-Nasser/Rafiq-AI-Assistant.git
cd rafiq
conda create -n rafiq python=3.11 -y && conda activate rafiq
pip install -r requirements.txt
```

### 2. Execution
```bash
# Start the full Rafiq system
python graph/main.py
```

---

## 🗺️ Roadmap
- [x] Zoom Native API Integration
- [x] Google Calendar Syncing
- [x] Persistent Memory (ChromaDB)
- [x] Browser Automation (Computer Use)
- [x] Standardized Project Workspace
- [ ] Microsoft Teams Native API Support
- [ ] Advanced Voice Synthesis (Edge TTS)

---

<div align="center">
  <h3>Built with ❤️ — Rafiq AI Assistant</h3>
  <p>The OS that grows with you.</p>
</div>
