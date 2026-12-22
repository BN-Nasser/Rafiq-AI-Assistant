# Rafiq API server: app setup, middleware, static mounts, router wiring.
import os
import warnings
from pathlib import Path

# Load active profile from config/envs/ early to populate environment variables
def load_active_profile_env():
    """Load the active model profile from config/envs/ into os.environ"""
    try:
        import json
        config_path = Path(__file__).resolve().parent / "config.json"
        with open(config_path, encoding="utf-8") as f:
            config = json.load(f)
        
        # Determine which profile to load based on config
        api_provider = config.get("model_config", {}).get("api_provider", "gemini")
        
        from config.config import ENVS_DIR
        
        # Load profile-specific env (e.g. gemini.env)
        files_to_load = [ENVS_DIR / f"{api_provider}.env", ENVS_DIR / "services.env"]
        
        for env_file in files_to_load:
            if env_file.exists():
                print(f"[Setup] Loading {env_file.name}...")
                with open(env_file, encoding='utf-8') as fh:
                    for line in fh:
                        line = line.strip()
                        if line and not line.startswith('#') and '=' in line:
                            key, val = line.split('=', 1)
                            key = key.strip()
                            val = val.strip().strip('"').strip("'")
                            os.environ[key] = val
                print(f"[Setup] {env_file.name} loaded successfully")
            else:
                print(f"[Warning] Env file not found: {env_file}")
    except Exception as e:
        print(f"[Warning] Failed to load envs: {e}")

load_active_profile_env()

# Quiet mode - Suppress all non-critical warnings
warnings.filterwarnings("ignore")
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["CHROMA_TELEMETRY_ENABLED"] = "False"
os.environ["POSTHOG_DISABLED"] = "1"
os.environ["OTEL_SDK_DISABLED"] = "true"

# Prevent ChromaDB telemetry errors via logging
import logging
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
logger = logging.getLogger("Rafiq.Server")

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from api.endpoints import router as api_router
from agents.memory_agent.agent import get_memory_manager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from utils.api_token import token_ok

app = FastAPI(title="Rafiq API", version="2.0")
app.include_router(api_router)

# Scheduler for Maintenance
scheduler = AsyncIOScheduler()

@scheduler.scheduled_job("cron", hour=3, minute=0)
async def daily_memory_cleanup():
    try:
        manager = get_memory_manager()
        manager.cleanup_expired()
        print("[Scheduler] Daily memory cleanup completed successfully.")
    except Exception as e:
        print(f"[Scheduler Error] Memory cleanup failed: {e}")

# Proactive checks (core/scheduler): opt-in via RAFIQ_PROACTIVE=1.
# Quiet hours + per-day dedupe enforced by the planner; jobs only log an
# event for now (briefing delivery is Phase 4), never spam channels.
from core.scheduler import ProactivePlanner, default_checks, proactive_enabled
if proactive_enabled():
    _planner = ProactivePlanner(default_checks())
    for _check in _planner.checks:
        def _make_job(check):
            async def _job():
                from datetime import datetime as _dt
                if _planner.should_notify(check, _dt.now()):
                    print(f"[Proactive] {check.name}: {check.description}")
            return _job
        scheduler.add_job(_make_job(_check),
                          CronTrigger.from_crontab(_check.cron),
                          id=f"proactive-{_check.name}", replace_existing=True)

# Optional API token: when API_TOKEN is set, /api/* needs
# "Authorization: Bearer <token>" or "X-API-Token". Off by default.
@app.middleware("http")
async def api_token_guard(request, call_next):
    if not token_ok(request):
        return JSONResponse({"detail": "invalid or missing API token"}, status_code=401)
    return await call_next(request)

# Structured logging + trace id per request (core/observability).
# Registered after the token guard so it wraps it: every request gets a
# trace id, echoed as X-Trace-Id; method/path/status only, never bodies.
from core.observability import get_logger as _core_logger, log_event, new_trace_id
_request_logger = _core_logger("rafiq.http")

@app.middleware("http")
async def trace_guard(request, call_next):
    trace_id = new_trace_id()
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    log_event(_request_logger, "http_request", method=request.method,
              path=request.url.path, status=response.status_code)
    return response

# CORS
# The web UI is served same-origin (mounted at "/") and uses relative /api paths,
# so no cross-origin browser access is required in normal use. Cross-origin calls
# are limited to localhost development origins; add more via the CORS_ORIGINS env
# var (comma-separated). Never allow "*" with credentials: any website could then
# read this local API (chat history, tasks, files) from the user's browser.
_cors_origins = [
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:8765",
    "http://127.0.0.1:8765",
]
_extra_origins = os.environ.get("CORS_ORIGINS", "").strip()
if _extra_origins:
    _cors_origins.extend(o.strip() for o in _extra_origins.split(",") if o.strip())
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Route modules (split from this file; see config/routes/)
from config.routes.gateway import router as gateway_router
from config.routes.health import router as health_router
from config.routes.config_api import router as config_api_router
from config.routes.integrations import router as integrations_router
from config.routes.channels import router as channels_router
from config.routes.onboarding import router as onboarding_router
from config.routes.chat import router as chat_router
from config.routes.gmail import router as gmail_router
from config.routes.interests import router as interests_router
from config.routes.memory import router as memory_router
from config.routes.tasks import router as tasks_router
from config.routes.presentation import router as presentation_router

app.include_router(gateway_router)
app.include_router(health_router)
app.include_router(config_api_router)
app.include_router(integrations_router)
app.include_router(channels_router)
app.include_router(onboarding_router)
app.include_router(chat_router)
app.include_router(gmail_router)
app.include_router(interests_router)
app.include_router(memory_router)
app.include_router(tasks_router)
app.include_router(presentation_router)

ui_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "ui")
if os.path.exists(ui_path):
    app.mount("/", StaticFiles(directory=ui_path, html=True), name="ui")

# Mount Analysis Charts
analysis_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data/analysis")
if not os.path.exists(analysis_path):
    os.makedirs(analysis_path)
app.mount("/data/analysis", StaticFiles(directory=analysis_path), name="analysis")

# Mount uploads so uploaded attachments are served statically under /data/uploads
uploads_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data/uploads")
if not os.path.exists(uploads_path):
    os.makedirs(uploads_path)
app.mount("/data/uploads", StaticFiles(directory=uploads_path), name="uploads")

# Mount tasks so generated plan files are served under /data/tasks
tasks_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data/tasks")
if not os.path.exists(tasks_path):
    os.makedirs(tasks_path)
app.mount("/data/tasks", StaticFiles(directory=tasks_path), name="tasks")

@app.on_event("startup")
async def startup_event():
    scheduler.start()
    print("[Server] Scheduler started.")
    
    # Pre-warm models at startup so first message is fast
    import asyncio
    async def _prewarm():
        try:
            # 1. Pre-warm Embedding Model
            from utils.helpers import get_embedding_model
            get_embedding_model()
            print("[Server] Embedding model pre-warmed.")
            
            # 2. Pre-warm LLM client
            from utils.model_router import get_model_router
            get_model_router().get_llm_for_task("chat")
            print("[Server] LLM client pre-warmed.")
            
            # 3. Pre-warm Memory Manager
            from agents.memory_agent.agent import get_memory_manager
            get_memory_manager()
            print("[Server] Memory manager pre-warmed.")
        except Exception as e:
            print(f"[Server] Pre-warm notice: {e}")
            
    from utils.background import spawn

    spawn(_prewarm(), "prewarm")
