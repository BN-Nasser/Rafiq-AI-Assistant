# Rafiq AI Assistant — Setup Guide

## Requirements
- Python 3.11
- Conda (Anaconda or Miniconda)
- Ollama (for local models)
- Git
- Docker Engine 24+
- Docker Compose v2+

## Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/BN-Nasser/Rafiq-AI-Assistant.git
cd rafiq
```

### 2. Create and activate Conda environment
```bash
conda create -n rafiq python=3.11 -y
conda activate rafiq
```

### 3. Install all dependencies

#### A. System Packages (Required for OCR and Image Intelligence)

**On Linux (Ubuntu/Debian):**
```bash
sudo apt-get update && sudo apt-get install -y tesseract-ocr libtesseract-dev libgl1-mesa-glx libglib2.0-0 poppler-utils
```

**On Windows:**
1.  **Tesseract OCR:** 
    - Download the installer from [UB Mannheim](https://github.com/UB-Mannheim/tesseract/wiki).
    - Install it (usually to `C:\Program Files\Tesseract-OCR`).
    - Add `C:\Program Files\Tesseract-OCR` to your System **PATH**.
2.  **Poppler (for PDF):**
    - Download the latest binary from [this link](https://github.com/oschwartz10612/poppler-windows/releases/).
    - Extract it and add the `bin` folder to your System **PATH**.

#### B. Python Packages
```bash
pip install -r requirements.txt
```

### 4. Start infrastructure services (required)
Start all backend services before running the app:
```bash
docker compose up -d
```

Services started:
| Service | Port | Purpose |
|---------|------|---------|
| Elasticsearch | 9200 | Search & RAG |
| Redis | 6379 | Cache & Queue |
| MinIO | 9000 | File Storage |
| MySQL | 3306 | Database |

Check all services are running:
```bash
make health
```

Expected output:
✅ elasticsearch    OK
✅ redis            OK
✅ minio            OK
✅ mysql            OK

### 5. Configure your model
Open `config/settings.py` and set:
```python
MODEL_PROVIDER = "qwen"   # or "phi3", "grok", "gemini"
```

### 6. Set up API keys
Copy the example env files and fill in your keys:
- `config/envs/grok.env`   → Add your Groq API key
- `config/envs/gemini.env` → Add your Gemini API key
- Add your Tavily API key in `config/settings.py`

### 7. Install Ollama (for local models)
Download from: https://ollama.com

Then pull your model:
```bash
ollama pull qwen2.5:3b-instruct-q5_K_M
ollama pull phi3:3.8b
```

### 8. Run Rafiq

**On Linux:**
```bash
python graph/main.py
```

**On Windows:**
```bash
python -m uvicorn config.server:app --host 0.0.0.0 --port 8000 --reload
```

The application will be available at: `http://localhost:8000`

### 9. Stop services when done (optional)
```bash
docker compose down
```

## Model Options

| Provider | Model | Type | Cost |
|----------|-------|------|------|
| qwen | qwen2.5:3b-instruct-q5_K_M | Local | Free |
| phi3 | phi3:3.8b | Local | Free |
| grok | llama-3.3-70b-versatile | Cloud | Paid |
| gemini | gemini-2.0-flash | Cloud | Paid |

## Project Structure
RAFIQ/
├── agents/          → AI agents (memory, file, report, briefing)
├── config/          → Model configuration and API keys
├── core/            → RAGFlow engine (document parsing + RAG)
├── data/            → Local storage (memory, uploads, reports)
├── orchestrator/    → LangGraph workflow management
├── ui/              → Streamlit interface
└── requirements.txt → All dependencies

## Common Issues

### docker compose command not found
If Docker is installed but `docker compose` is unavailable, install Docker Compose v2 plugin.

For Linux systems where the plugin package is not available, use the Docker CLI plugin binary under:
```bash
$HOME/.docker/cli-plugins/docker-compose
```

### Ollama not responding
Make sure Ollama is running:
```bash
ollama serve
```

### ChromaDB error
Delete and recreate the database:
```bash
rm -rf data/chroma_db/
```

### Import errors
Make sure you activated the conda environment:
```bash
conda activate rafiq
```
## Data Storage

All data is stored locally in data/ folder:
data/
├── chroma_db/      ← Vector memory (ChromaDB)
├── elasticsearch/  ← Search index
├── redis/          ← Cache data
├── minio/          ← Uploaded files
├── mysql/          ← Database
├── reports/        ← Generated reports
└── uploads/        ← User uploads
