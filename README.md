---

<div align="center">

# 🤖 Rafiq — AI Assistant
### *Your Intelligent Personal Assistant That Never Forgets*

[![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.1.19-green)](https://langchain-ai.github.io/langgraph/)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-0.5.3-orange)](https://chromadb.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35-red?logo=streamlit)](https://streamlit.io)
[![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

**Rafiq** is a multi-agent AI assistant system that works 24/7,  
remembers everything you tell it, and automates your repetitive work tasks.

[Features](#features) • [Quick Start](#quick-start) • 
[Agents](#agents) • [Architecture](#architecture) • [Setup](#setup)

</div>

---

## What is Rafiq?

Imagine having a brilliant employee who works 24 hours a day,
never takes a day off, and remembers every single thing 
you've ever told them — from day one.

**That's Rafiq.**

Unlike regular AI tools that forget everything when you close the chat,
Rafiq builds a persistent memory of your projects, clients, preferences,
and work style. The more you use it, the smarter it gets.

---

## Features

### 🧠 Persistent Memory
Rafiq remembers everything across sessions using ChromaDB vector database.
Tell it something once — it never forgets.

### 📄 File Intelligence  
Drop any PDF, Word, or Excel file. Rafiq reads it, understands it,
summarizes it, and saves it to memory for future reference.

### 📊 Professional Reports
Give Rafiq raw data or text — it generates a beautifully formatted
Word document with structured sections and charts automatically.

### 🌅 Daily Briefing
Every morning, Rafiq sends you a structured summary of your pending
tasks combined with the latest news in your field.

### 🔄 Multi-Model Support
Switch between local models (Qwen2.5, Phi3 via Ollama) and cloud 
APIs (Groq, Gemini) by changing a single line of code.

### 🔒 Privacy First
Run entirely on your machine with local models.
Your data never leaves your computer.

---

## Agents

| Agent | What it does |
|-------|-------------|
| 🧠 **MemoryAgent** | Saves and retrieves information using semantic search |
| 📄 **FileAgent** | Reads PDF, Word, Excel and extracts knowledge |
| 📊 **ReportAgent** | Generates professional Word reports with charts |
| 🌅 **BriefingAgent** | Creates daily morning summaries with news + tasks |

---

## Architecture
User Input (Streamlit UI)
↓
Orchestrator (LangGraph)
↓
┌─────┴──────────────────┐
│                        │
Memory Agent          File Agent
│                        │
└──────────┬─────────────┘
│
core/ (RAGFlow Engine)
├── deepdoc/   → Document parsing
├── rag/       → Semantic search
├── memory/    → Vector storage
└── common/    → Shared utilities
│
ChromaDB (Persistent Memory)

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| LLM (Local) | Ollama + Qwen2.5 / Phi3 |
| LLM (Cloud) | Groq API / Gemini API |
| Agent Framework | LangGraph + LangChain |
| Vector Database | ChromaDB |
| Embeddings | Sentence Transformers |
| Document Parsing | RAGFlow DeepDoc Engine |
| File Processing | PyMuPDF + python-docx + openpyxl |
| News Search | Tavily API |
| Scheduling | APScheduler |
| UI | Streamlit |

---

## Quick Start

### Prerequisites
- Python 3.11+
- Conda
- Ollama (for local models)

### Installation

```bash
# 1. Clone the repository
git clone https://github.com/MO-NASSER9/rafiq-ai-assistant.git
cd rafiq

# 2. Create conda environment
conda create -n rafiq python=3.11 -y
conda activate rafiq

# 3. Install dependencies
pip install -r requirements.txt

# 4. Pull local model (optional)
ollama pull qwen2.5:3b-instruct-q5_K_M

# 5. Configure model in config/settings.py
# Change MODEL_PROVIDER = "qwen"

# 6. Run Rafiq
streamlit run ui/app.py
```

---

## Model Configuration

Open `config/settings.py` and change one line:

```python
# Choose your model:
MODEL_PROVIDER = "qwen"    # Local — Free, Private
MODEL_PROVIDER = "phi3"    # Local — Free, Fast  
MODEL_PROVIDER = "grok"    # Cloud — Powerful
MODEL_PROVIDER = "gemini"  # Cloud — Multimodal
```

That's it. The entire system switches automatically.

---

## Project Structure
RAFIQ/
├── 🤖 agents/
│   ├── base_agent.py          → Parent class for all agents
│   ├── memory_agent/          → Long-term memory management
│   ├── file_agent/            → Document reading and parsing
│   ├── report_agent/          → Professional report generation
│   └── briefing_agent/        → Daily morning summaries
│
├── ⚙️ config/
│   ├── settings.py            → Central configuration
│   └── envs/                  → Model-specific env files
│       ├── qwen.env
│       ├── phi3.env
│       ├── grok.env
│       └── gemini.env
│
├── 🔧 core/                   → RAGFlow Engine (do not modify)
│   ├── deepdoc/               → Advanced document parsing
│   ├── rag/                   → Retrieval augmented generation
│   ├── memory/                → Memory management engine
│   └── common/                → Shared utilities
│
├── 🗃️ data/
│   ├── chroma_db/             → Vector memory (auto-generated)
│   ├── uploads/               → User uploaded files
│   └── reports/               → Generated Word reports
│
├── 🔀 orchestrator/
│   ├── graph.py               → LangGraph agent workflow
│   └── router.py              → Request routing logic
│
├── 🖥️ ui/
│   └── app.py                 → Streamlit web interface
│
├── 📋 requirements.txt        → All dependencies with versions
├── 📖 SETUP.md                → Detailed setup instructions
└── 📄 README.md               → This file

---

## Roadmap

- [x] Memory Agent with ChromaDB
- [x] File Agent (PDF, Word, Excel)
- [x] Report Agent with Word generation
- [x] Daily Briefing Agent
- [x] Multi-model support (Qwen, Phi3, Groq, Gemini)
- [ ] Email Agent (Gmail integration)
- [ ] Research Agent (Tavily deep search)
- [ ] Streamlit UI (full interface)
- [ ] LangGraph Orchestrator
- [ ] WhatsApp / Telegram integration

---

## Contributing

Contributions are welcome!
Please read the setup guide and open a pull request.

---

## License

MIT License — feel free to use, modify, and distribute.

---

<div align="center">
Built with ❤️ — Rafiq AI Assistant
</div>

---