# Analysis Engine Ready with Plotly Support
import asyncio
import os
import requests
import warnings
from pathlib import Path

# Load active profile from config/envs/ early to populate environment variables
def load_active_profile_env():
    """Load the active model profile from config/envs/ into os.environ"""
    try:
        import json
        config_path = Path(__file__).resolve().parent / "config.json"
        with open(config_path) as f:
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

import uuid
import json
import time
from datetime import datetime
from fastapi import FastAPI, Request, Form, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from config.config import get_active_profile, get_active_profile_name, get_available_models, load_model_profile, get_reports_dir
from config.task_payload import normalize_task_payload
from config.task_rewriter import apply_targeted_rewrite
from graph.pipeline import build_pipeline
from api.endpoints import router as api_router
from agents.memory_agent.agent import get_memory_manager
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from agents.services.task_runner.engine import TaskExecutionEngine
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

# Optional API token: when API_TOKEN is set, /api/* needs
# "Authorization: Bearer <token>" or "X-API-Token". Off by default.
@app.middleware("http")
async def api_token_guard(request, call_next):
    if not token_ok(request):
        return JSONResponse({"detail": "invalid or missing API token"}, status_code=401)
    return await call_next(request)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Job State Storage (in-memory)
jobs = {}

# Build the pipeline
pipeline = build_pipeline()

# ─── Gateway API Endpoints ────────────────────────────────────────
@app.get("/api/gateway/status")
async def gateway_status():
    """Get Gateway status including active sessions and channels."""
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    return gw.get_status()

@app.post("/api/gateway/approve")
async def gateway_approve_pairing(request: Request):
    """Approve a DM pairing code."""
    data = await request.json()
    channel = data.get("channel", "")
    code = data.get("code", "")
    if not channel or not code:
        return JSONResponse(status_code=400, content={"error": "channel and code required"})
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    sender_id = gw.approve_pairing(channel, code)
    if sender_id:
        return {"status": "approved", "sender_id": sender_id}
    return JSONResponse(status_code=404, content={"error": "Invalid or expired code"})

@app.get("/api/gateway/sessions")
async def gateway_sessions():
    """List all active sessions."""
    from integrations.gateway.gateway import get_gateway
    gw = get_gateway()
    return {"sessions": [
        {"id": s.id, "channel": s.channel, "trust": s.trust.value,
         "messages": s.message_count, "last_active": s.last_active}
        for s in gw.sessions.list_active()
    ]}

@app.get("/api/health")
async def health_check():
    """System-wide health check for Rafiq components."""
    from utils.model_router import get_model_router
    from services.mcp.server import mcp_server
    
    health = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {
            "llm": "unknown",
            "memory": "unknown",
            "whatsapp": "unknown",
            "mcp": "unknown"
        }
    }
    
    # 1. LLM Check
    try:
        router = get_model_router()
        llm = router.get_llm_for_task("chat")
        health["services"]["llm"] = "ready"
    except Exception:
        health["services"]["llm"] = "error"
        health["status"] = "degraded"

    # 2. Memory Check
    try:
        manager = get_memory_manager()
        if manager:
            health["services"]["memory"] = "ready"
    except Exception:
        health["services"]["memory"] = "error"
        health["status"] = "degraded"

    # 3. WhatsApp Bridge Check
    try:
        wa_res = requests.get("http://localhost:3001/status", timeout=2)
        if wa_res.status_code == 200:
            health["services"]["whatsapp"] = wa_res.json().get("status", "connected")
    except Exception:
        health["services"]["whatsapp"] = "not_running"

    # 4. MCP Check
    try:
        if mcp_server._server_process and mcp_server._server_process.poll() is None:
            health["services"]["mcp"] = "running"
        else:
            health["services"]["mcp"] = "idle"
    except Exception:
        health["services"]["mcp"] = "error"

    return health

@app.get("/api/config")
async def get_config():
    profile = get_active_profile()
    return {
        "env_type": "local" if profile.get("client_type") == "local" else "cloud",
        "model": get_active_profile_name(),
        "raw_model": profile.get("model_name")
    }

@app.get("/api/models")
async def get_models():
    return {"models": get_available_models()}

@app.get("/api/personalities")
async def get_personalities():
    """List all available personality presets."""
    from config.personalities import get_all_personalities
    from agents.memory_agent.tools.user_profile import UserProfile
    profile = UserProfile().load()
    return {
        "personalities": get_all_personalities(),
        "current": profile.get("personality", "friendly"),
        "nickname": profile.get("nickname", ""),
    }

@app.post("/api/profile/update")
async def update_profile(
    nickname: str = Form(None),
    personality: str = Form(None),
):
    """Update user nickname and/or personality from the UI."""
    from agents.memory_agent.tools.user_profile import UserProfile
    from config.personalities import PERSONALITIES
    profile_mgr = UserProfile()
    profile = profile_mgr.load()
    changed = False
    
    if nickname is not None and nickname.strip():
        profile["nickname"] = nickname.strip()
        profile["nickname_asked"] = True
        changed = True
    
    if personality and personality in PERSONALITIES:
        profile["personality"] = personality
        changed = True
    
    if changed:
        profile_mgr.save(profile)
    
    return {
        "status": "updated" if changed else "no_change",
        "nickname": profile.get("nickname", ""),
        "personality": profile.get("personality", "friendly"),
    }

@app.get("/api/integrations/status")
async def get_integrations_status():
    """Checks connection status for all external services."""
    BASE_DIR = Path(__file__).resolve().parent.parent
    SERVICES_ENV = BASE_DIR / "config" / "envs" / "services.env"
    
    # Ensure env variables are loaded from the latest services.env
    if SERVICES_ENV.exists():
        with open(SERVICES_ENV, "r") as f:
            for line in f:
                if "=" in line:
                    p = line.strip().split("=", 1)
                    if len(p) == 2: os.environ[p[0]] = p[1]

    status = {
        "google": {"connected": False, "scopes": [], "expiry": None},
        "notion": {"connected": False, "database": None},
        "telegram": {"connected": False},
        "whatsapp": {"connected": False},
        "github": {"connected": False}
    }
    
    # 1. Check Google
    token_path = BASE_DIR / "data" / "gmail_token.json"
    if token_path.exists():
        try:
            with open(token_path, 'r') as f:
                creds = json.load(f)
            status["google"]["connected"] = True
            status["google"]["scopes"] = creds.get("scopes", [])
            status["google"]["expiry"] = creds.get("expiry")
            status["google"]["has_calendar"] = any("calendar" in s for s in status["google"]["scopes"])
        except Exception as e:
            print(f"[Debug] Google status check failed: {e}")

    # 2. Check Notion
    notion_key = os.environ.get("NOTION_API_KEY")
    notion_db = os.environ.get("NOTION_DATABASE_ID")
    
    if notion_key and len(notion_key) > 10:
        status["notion"]["connected"] = True
        if notion_db:
            try:
                import requests
                url = f"https://api.notion.com/v1/databases/{notion_db}"
                headers = {
                    "Authorization": f"Bearer {notion_key}",
                    "Notion-Version": "2022-06-28"
                }
                resp = requests.get(url, headers=headers, timeout=5)
                if resp.status_code == 200:
                    db_data = resp.json()
                    title_list = db_data.get("title", [])
                    status["notion"]["database"] = title_list[0].get("plain_text", "Untitled") if title_list else "Database Found"
            except Exception as e:
                pass

    # 3. Check Telegram
    tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tg_token and len(tg_token) > 10:
        status["telegram"]["connected"] = True

    # 4. Check WhatsApp (Live Status)
    wa_session = BASE_DIR / "integrations" / "whatsapp" / ".wwebjs_auth"
    if wa_session.exists():
        status["whatsapp"]["connected"] = True
        
        # Verify with live bridge if possible
        try:
            import httpx
            # Run sync because we are in async endpoint but let's use httpx.AsyncClient safely
            async with httpx.AsyncClient() as client:
                res = await client.get("http://localhost:3001/status", timeout=1.0)
                wa_data = res.json()
                if wa_data.get("status") != "ready":
                    status["whatsapp"]["connected"] = False
        except:
            pass

    # 5. Check GitHub
    gh_token = os.environ.get("GITHUB_TOKEN")
    if gh_token and len(gh_token) > 10:
        status["github"]["connected"] = True

    return status

@app.post("/api/integrations/setup")
async def setup_integration(request: Request):
    """Save integration credentials to services.env"""
    data = await request.json()
    service = data.get("service")
    creds = data.get("credentials", {})
    
    if not service:
        return JSONResponse(status_code=400, content={"error": "Service name is required"})
    
    env_file = Path(__file__).resolve().parent / "envs" / "services.env"
    
    # Read existing env
    lines = []
    if env_file.exists():
        with open(env_file, "r") as f:
            lines = f.readlines()
            
    updates = {}
    if service == "notion":
        updates = {
            "NOTION_API_KEY": creds.get("apiKey"),
            "NOTION_DATABASE_ID": creds.get("databaseId")
        }
    elif service == "telegram":
        updates = {
            "TELEGRAM_BOT_TOKEN": creds.get("botToken")
        }
    elif service == "github":
        updates = {
            "GITHUB_TOKEN": creds.get("token")
        }
        
    # Apply updates
    new_lines = []
    processed_keys = set()
    
    for line in lines:
        matched = False
        for key, value in updates.items():
            if line.startswith(f"{key}=") or line.startswith(f"export {key}="):
                new_lines.append(f"{key}={value}\n")
                processed_keys.add(key)
                matched = True
                break
        if not matched:
            new_lines.append(line)
            
    for key, value in updates.items():
        if key not in processed_keys:
            new_lines.append(f"{key}={value}\n")
            
    # Write back
    with open(env_file, "w") as f:
        f.writelines(new_lines)
        
    # Update current process environment
    for key, value in updates.items():
        if value:
            os.environ[key] = value
            
    return {"status": "success", "message": f"Integration {service} configured successfully"}

@app.get("/api/config/channels")
async def get_channels():
    from pathlib import Path
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path) as f:
            config = json.load(f)
    return config.get("channels", {})

@app.post("/api/config/channels")
async def update_channels(request: Request):
    data = await request.json()
    new_channels = data.get("channels")
    if not new_channels:
        return JSONResponse(status_code=400, content={"error": "No channels provided"})
    
    from pathlib import Path
    config_path = Path(__file__).resolve().parent / "config.json"
    config = {}
    if config_path.exists():
        with open(config_path) as f:
            config = json.load(f)
    
    config["channels"] = new_channels
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)
    
    # Reload server or main process would be better, but for now we just save
    return {"status": "success", "channels": new_channels}

@app.get("/api/onboarding/status")
async def get_onboarding_status():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    if not setup_file.exists():
        return {"complete": False}
    
    with open(setup_file) as f:
        try:
            data = json.load(f)
            # Consider it complete if either UI says complete or terminal setup is complete
            is_complete = data.get("ui_complete", False) or data.get("status") == "complete"
            return {"complete": is_complete}
        except:
            return {"complete": False}

@app.post("/api/onboarding/complete")
async def complete_onboarding():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    
    data = {"status": "complete", "date": datetime.now().isoformat(), "ui_complete": True}
    
    if setup_file.exists():
        with open(setup_file, "r") as f:
            try:
                existing = json.load(f)
                existing.update(data)
                data = existing
            except:
                pass
                
    with open(setup_file, "w") as f:
        json.dump(data, f, indent=2)
        
    return {"status": "success"}

@app.post("/api/onboarding/reset")
async def reset_onboarding():
    from pathlib import Path
    import json
    setup_file = Path(__file__).resolve().parent / "SETUP_COMPLETE.json"
    if setup_file.exists():
        with open(setup_file, "r") as f:
            try:
                data = json.load(f)
                data["ui_complete"] = False
                with open(setup_file, "w") as f2:
                    json.dump(data, f2, indent=2)
            except:
                pass
    return {"status": "success"}

@app.post("/api/config/env")
async def update_env(request: Request):
    data = await request.json()
    key = data.get("key")
    value = data.get("value")
    
    if not key or value is None:
        return JSONResponse(status_code=400, content={"error": "Key and value are required"})
    
    from pathlib import Path
    env_path = Path(__file__).resolve().parent / "envs" / "services.env"
    env_path.parent.mkdir(parents=True, exist_ok=True)
    
    lines = []
    if env_path.exists():
        with open(env_path, "r") as f:
            lines = f.readlines()
            
    found = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{key}="):
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)
            
    if not found:
        new_lines.append(f"{key}={value}\n")
        
    with open(env_path, "w") as f:
        f.writelines(new_lines)
        
    # Update current process environment
    os.environ[key] = value
    
    return {"status": "success"}

@app.get("/api/models/active")
async def get_active_model():
    return {"model": get_active_profile_name()}

@app.post("/api/models/load")
async def load_model(request: Request):
    data = await request.json()
    model = data.get("model")
    if model:
        try:
            load_model_profile(model)
            # Return detailed info about the switch
            from config.config import get_active_profile, detect_provider_from_profile
            profile = get_active_profile()
            provider = detect_provider_from_profile(profile)
            return {
                "status": "success",
                "model": model,
                "provider": provider,
                "model_name": profile.get("model_name", ""),
                "mode": "local_only" if provider == "local" else "api_only"
            }
        except Exception as e:
            return JSONResponse(status_code=400, content={"error": str(e)})
    return JSONResponse(status_code=400, content={"error": "No model provided"})

async def run_pipeline_task(job_id: str, state: dict):
    jobs[job_id]["status"] = "running"
    jobs[job_id]["events"] = []
    
    try:
        # Define real-time emitter for agent events
        def sse_emitter(agent_event: dict):
            logger.info(f"[SSE Emitter] Queuing event: {agent_event.get('step')} - {agent_event.get('current_action')}")
            jobs[job_id]["events"].append({
                "event": "progress",
                "data": json.dumps(agent_event)
            })

        # Initial event to show immediate activity
        initial_event = {
            "step": "memory_recall",
            "node": "memory_recall",
            "status": "running",
            "current_action": "Recalling context and checking personal memory...",
            "timestamp": time.time()
        }
        sse_emitter(initial_event)
        
        config = {"configurable": {"thread_id": job_id}}
        final_state = state.copy()
        final_state["emitter"] = sse_emitter # Inject the bridge
        
        # Iterate over the graph stream to capture intermediate state updates
        async for chunk in pipeline.astream(final_state, config):
            current_node = list(chunk.keys())[0]
            node_state = chunk[current_node]
            logger.info(f"DEBUG: Node {current_node} completed. Updates: {list(node_state.keys())}")
            if "show_task_input" in node_state:
                logger.info(f"DEBUG: show_task_input found in {current_node} update: {node_state['show_task_input']}")
            
            final_state.update(node_state)
            logger.info(f"DEBUG: Final State show_task_input after {current_node}: {final_state.get('show_task_input')}")
            
            jobs[job_id]["state"] = final_state.copy()
            jobs[job_id]["events"].append({
                "event": "progress",
                "data": json.dumps({
                    "step": final_state.get("current_step", current_node),
                    "node": current_node,
                    "intent": final_state.get("intent"),
                    "selected_block": final_state.get("selected_block"),
                    "agent_queue": final_state.get("agent_queue"),
                    "router_thinking": final_state.get("router_thinking"),
                    "router_confidence": final_state.get("router_confidence"),
                    "auto_searched": final_state.get("auto_searched"),
                    "current_action": final_state.get("current_action"),
                    "timestamp": time.time()
                })
            })
            
        logger.info(f"DEBUG: Job {job_id} COMPLETED. Final State Keys: {list(final_state.keys())}")
        logger.info(f"DEBUG: show_task_input value: {final_state.get('show_task_input')}")
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["state"] = final_state

        raw_reply = final_state.get("chat_reply", "")
        if isinstance(raw_reply, list):
            reply = "\n".join(
                (item.get("text") or item.get("content") or str(item))
                if isinstance(item, dict) else str(item)
                for item in raw_reply
            ).strip()
        elif isinstance(raw_reply, dict):
            reply = str(raw_reply.get("text") or raw_reply.get("content") or raw_reply)
        else:
            reply = str(raw_reply or "")
        jobs[job_id]["reply"] = reply
        
    except Exception as e:
        import traceback
        traceback.print_exc()
        jobs[job_id]["status"] = "error"
        jobs[job_id]["error"] = str(e)
        # Quota messages are already written for people; everything else stays in the log.
        if str(e).startswith("Quota Exceeded"):
            jobs[job_id]["reply"] = str(e)
        else:
            jobs[job_id]["reply"] = "Sorry, something went wrong while handling that. Please try again. The details are in the server log."

@app.post("/api/chat/whatsapp")
async def chat_whatsapp_endpoint(request: Request, background_tasks: BackgroundTasks):
    data = await request.json()
    
    async def process_whatsapp_message(payload):
        from integrations.channel_adapter import from_whatsapp, send_response, send_typing, materialize_whatsapp_uploads
        from graph.pipeline import build_pipeline
        import asyncio
        
        std_input = from_whatsapp(payload)

        # Master switch: when replies are paused, nothing is answered (owner included)
        from utils.contact_groups import replies_paused
        if replies_paused():
            logger.info("[WhatsApp] Replies are paused; message not answered.")
            return
        
        # Security: Only reply to the configured owner
        owner_number = os.environ.get("WHATSAPP_OWNER_NUMBER", "")
        sender_number = payload.get("senderNumber") or std_input.sender_id
        group_persona = None
        # The owner (env) is always allowed. When no owner is set, only
        # group-approved contacts get replies (deny by default).
        if not (owner_number and sender_number.startswith(owner_number)):
            # Contact groups with "reply" ON may also get replies (OFF by default, owner always allowed)
            from utils.contact_groups import sender_may_reply, persona_for_sender
            if sender_may_reply(sender_number):
                group_persona = persona_for_sender(sender_number)
            else:
              logger.info(f"[WhatsApp] Ignored message from unauthorized sender: {std_input.sender_id} (number: {sender_number})")
              return
        
        typing_active = True
        async def keep_typing():
            while typing_active:
                await send_typing("whatsapp", std_input.sender_id)
                await asyncio.sleep(4)
                
        typing_task = asyncio.create_task(keep_typing())
        
        try:
            materialize_whatsapp_uploads(std_input)
            
            # Handle Voice Messages (STT)
            if std_input.is_voice and std_input.has_files:
                from agents.tools.voice.stt import transcribe_audio
                from integrations.channel_adapter import _normalize_reply_text
                voice_file = std_input.files[0] if std_input.files else None
                if voice_file and isinstance(voice_file, str) and os.path.exists(voice_file):
                    try:
                        logger.info(f"[WhatsApp] Starting STT for: {voice_file}")
                        text = transcribe_audio(voice_file)
                        std_input.user_input = text
                        logger.info(f"[WhatsApp] STT Success: {text[:50]}...")
                        
                        # Fix: Treat transcribed voice as pure text, not a file upload
                        std_input.has_files = False
                        std_input.files = []
                    except Exception as stt_err:
                        logger.error(f"[WhatsApp] STT Error: {stt_err}")
            
            # Handle empty messages with files or truly empty messages
            user_msg = (std_input.user_input or "").strip()
            if not user_msg and std_input.has_files:
                user_msg = "Describe or analyze the uploaded media/file."
            
            if not user_msg:
                # Ignore truly empty messages to prevent LLM errors
                return

            from graph.state_factory import create_initial_state
            pipeline_exec = build_pipeline()
            initial_state = create_initial_state(
                user_input=user_msg,
                sender_id=std_input.sender_id,
                channel="whatsapp",
                has_files=std_input.has_files,
                uploaded_files=std_input.files,
                is_voice_call=std_input.is_voice
            )
            if group_persona:
                # Reply-ON group member: that group's personality/name, and the owner's profile stays untouched
                initial_state["group_persona"] = group_persona
            result = await pipeline_exec.ainvoke(initial_state)
            
            # Voice output (TTS) if input was voice
            if std_input.is_voice:
                try:
                    from agents.tools.voice.tts import text_to_speech
                    from integrations.channel_adapter import _normalize_reply_text
                    import uuid
                    
                    reply_text = result.get("chat_reply", "")
                    if isinstance(reply_text, (list, dict)):
                        reply_text = _normalize_reply_text(reply_text)
                    reply_text = (reply_text or "").strip()
                    
                    if reply_text and len(reply_text) > 5:
                        BASE_DIR = Path(__file__).resolve().parent.parent
                        reports_dir = BASE_DIR / "data" / "reports"
                        reports_dir.mkdir(parents=True, exist_ok=True)
                        voice_reply_path = str(reports_dir / f"wa_reply_{uuid.uuid4().hex}.mp3")
                        pref_voice = result.get("preferred_voice", "default")
                        
                        await text_to_speech(reply_text, voice_reply_path, voice_profile=pref_voice)
                        
                        # Only attach if file exists and is non-empty
                        if os.path.exists(voice_reply_path) and os.path.getsize(voice_reply_path) > 0:
                            result["voice_reply_path"] = voice_reply_path
                            logger.info(f"[WhatsApp] TTS OK: {os.path.getsize(voice_reply_path)} bytes")
                        else:
                            logger.warning("[WhatsApp] TTS produced empty file, sending text only")
                    else:
                        logger.warning(f"[WhatsApp] Reply too short for TTS: '{reply_text[:30]}'")
                except Exception as tts_err:
                    logger.error(f"[WhatsApp] TTS Error: {tts_err}")

            # Fallback: if reply is empty, send a helpful message instead of silence
            reply = result.get("chat_reply", "")
            if isinstance(reply, str):
                reply = reply.strip()
            if not reply:
                result["chat_reply"] = "عذراً، لم أتمكن من معالجة طلبك حالياً. هل يمكنك إعادة صياغته؟"
            
            await send_response(result, "whatsapp", std_input.sender_id)
            
        except Exception as e:
            print(f"[WhatsApp] Processing error: {e}")
        finally:
            typing_active = False
            typing_task.cancel()

    background_tasks.add_task(process_whatsapp_message, data)
    return {"status": "processing"}

@app.post("/api/tts")
async def tts_endpoint(request: Request):
    """Server-side TTS for the voice call UI. Returns audio/mpeg."""
    import uuid as _uuid
    data = await request.json()
    text = (data.get("text") or "").strip()
    lang = data.get("lang", "ar")
    pref_voice = data.get("voice_profile", "default")

    if not text:
        return JSONResponse(status_code=400, content={"error": "No text"})

    try:
        from agents.tools.voice.tts import text_to_speech
        BASE_DIR = Path(__file__).resolve().parent.parent
        reports_dir = BASE_DIR / "data" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        out = str(reports_dir / f"tts_{_uuid.uuid4().hex}.mp3")
        result = await text_to_speech(text, out, lang=lang, voice_profile=pref_voice)
        if result and os.path.exists(result) and os.path.getsize(result) > 0:
            return FileResponse(result, media_type="audio/mpeg")
        return JSONResponse(status_code=500, content={"error": "TTS failed"})
    except Exception as e:
        logger.error(f"[TTS API] Error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/api/chat")
async def chat_endpoint(
    background_tasks: BackgroundTasks,
    title: str = Form(""),
    session_id: str = Form(""),
    is_voice_call: str = Form(""),
    preferred_voice: str = Form(None),
    files: list[UploadFile] = File(None),
    local_paths: list[str] = Form(None)
):
    job_id = str(uuid.uuid4())
    voice_flag = is_voice_call.lower() in ("true", "1", "yes") if is_voice_call else False
    print(f"DEBUG: Received chat request. Title: {title}, Files count: {len(files) if files else 0}, voice={voice_flag}")
    
    # Process files if any
    uploaded_files = []
    if files:
        # Need to ensure uploads dir exists
        from config.config import get_uploads_dir
        uploads_dir = get_uploads_dir()
        for f in files:
            if f.filename and f.size > 0:
                file_path = uploads_dir / f"{job_id}_{f.filename}"
                with open(file_path, "wb") as buffer:
                    buffer.write(await f.read())
                uploaded_files.append(str(file_path))

                # Auto-detect voice recordings from Web UI
                if f.filename.lower().endswith((".webm", ".ogg", ".mp3", ".wav", ".m4a")):
                    voice_flag = True
                
    if local_paths:
        for p in local_paths:
            if os.path.exists(p):
                uploaded_files.append(p)

    # Transcribe voice audio files before pipeline (like WhatsApp/Telegram)
    user_text = title
    if voice_flag and uploaded_files:
        try:
            from agents.tools.voice.stt import transcribe_audio
            for fpath in uploaded_files:
                if fpath.lower().endswith((".webm", ".ogg", ".mp3", ".wav", ".m4a")):
                    logger.info(f"[WebUI] STT transcribing: {fpath}")
                    transcribed = transcribe_audio(fpath)
                    if transcribed and transcribed.strip():
                        user_text = transcribed.strip()
                        uploaded_files = [f for f in uploaded_files if f != fpath]
                        logger.info(f"[WebUI] STT result: {user_text[:80]}...")
                    break
        except Exception as stt_err:
            logger.error(f"[WebUI] STT Error: {stt_err}")

    # Initial State
    from graph.state_factory import create_initial_state
    state = create_initial_state(
        user_input=user_text,
        sender_id="web_user",
        channel="web",
        uploaded_files=uploaded_files,
        session_id=session_id or "default_session",
        is_voice_call=voice_flag
    )
    if preferred_voice:
        state["preferred_voice"] = preferred_voice

    jobs[job_id] = {
        "status": "pending",
        "state": state,
        "reply": ""
    }
    
    # Run pipeline in background
    background_tasks.add_task(run_pipeline_task, job_id, state)
    
    return {"job_id": job_id, "status": "started", "type": "generation"}

@app.get("/api/status/{job_id}")
async def get_status(job_id: str):
    if job_id not in jobs:
        return JSONResponse(status_code=404, content={"error": "Job not found"})
        
    async def event_generator():
        last_yielded_idx = 0
        while True:
            job = jobs.get(job_id)
            if not job:
                break
                
            status = job["status"]
            events = job.get("events", [])
            state = job.get("state", {})
            
            while last_yielded_idx < len(events):
                yield events[last_yielded_idx]
                last_yielded_idx += 1
                
            if status == "completed" or status == "error":
                # Ensure all events are flushed
                while last_yielded_idx < len(events):
                    yield events[last_yielded_idx]
                    last_yielded_idx += 1
                
            if status == "completed":
                yield {
                    "event": "done",
                    "data": json.dumps({
                        "reply": job.get("reply", ""),
                        "state": {
                            "preferred_voice": state.get("preferred_voice"),
                            "report_path_word": state.get("report_path_word"),
                            "report_path_pdf": state.get("report_path_pdf"),
                            "briefing_report_word": state.get("briefing_report_word"),
                            "briefing_report_pdf": state.get("briefing_report_pdf"),
                            "report_data": state.get("report_data"),
                            "scout_articles": state.get("articles"),
                            "scout_field": state.get("scout_field"),
                            "max_results": state.get("max_results"),
                            "briefing_content": state.get("briefing_content"),
                            "briefing": state.get("briefing_content"),
                            "briefing_greeting": state.get("briefing_greeting"),
                            "briefing_tasks": state.get("briefing_tasks"),
                            "briefing_news": state.get("briefing_news"),
                            "file_content": state.get("file_content"),
                            "intent": state.get("intent"),
                            "router_thinking": state.get("router_thinking"),
                            "router_confidence": state.get("router_confidence"),
                            "auto_searched": state.get("auto_searched"),
                            "agent_queue": state.get("agent_queue"),
                            "email_results": state.get("email_results"),
                            "meeting_minutes": state.get("meeting_minutes"),
                            "meeting_export_paths": state.get("meeting_export_paths"),
                            "show_task_input": state.get("show_task_input"),
                            "requires_confirmation": state.get("requires_confirmation"),
                            "files": state.get("files"),
                            "presentation_result": state.get("presentation_result")
                        }
                    })
                }
                break
            elif status == "error":
                yield {
                    "event": "error",
                    "data": json.dumps({"message": job.get("error", "Unknown error")})
                }
                break
                
            await asyncio.sleep(0.5)

    return EventSourceResponse(event_generator())

@app.get("/api/download/{job_id}/{format}")
async def download_file(job_id: str, format: str):
    """
    In the real implementation, the job state would contain the actual path.
    For now, we fetch it from the job state.
    """
    job = jobs.get(job_id)
    if not job or "state" not in job:
        return JSONResponse(status_code=404, content={"error": "File not found"})
        
    state = job["state"]
    path = state.get(f"report_path_{format}")
    
    if not path or not os.path.exists(path):
        return JSONResponse(status_code=404, content={"error": "File not found on disk"})
        
    filename = os.path.basename(path)
    return FileResponse(path, filename=filename)

@app.get("/api/gmail/status")
def gmail_status():
    import os
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    TOKEN_PATH = os.path.join(BASE_DIR, "../data/gmail_token.json")
    connected = os.path.exists(TOKEN_PATH)
    return {"connected": connected}

@app.get("/api/gmail/auth")
def gmail_auth():
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from config.settings import GMAIL_CREDENTIALS
        import os
        
        BASE_DIR = os.path.dirname(os.path.abspath(__file__))
        TOKEN_PATH = os.path.join(BASE_DIR, "../data/gmail_token.json")
        GMAIL_SCOPES = [
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/gmail.send",
            "https://www.googleapis.com/auth/gmail.modify",
            "https://www.googleapis.com/auth/gmail.labels",
            "https://www.googleapis.com/auth/calendar",
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/calendar.readonly",
            "https://www.googleapis.com/auth/calendar.events.readonly",
        ]
        
        if not os.path.exists(GMAIL_CREDENTIALS):
            return JSONResponse(status_code=400, content={"error": f"Credentials file not found at {GMAIL_CREDENTIALS}"})
            
        flow = InstalledAppFlow.from_client_secrets_file(GMAIL_CREDENTIALS, GMAIL_SCOPES)
        creds = flow.run_local_server(port=0)
        with open(TOKEN_PATH, "w") as token:
            token.write(creds.to_json())
            
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/?auth=success")
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/interests")
def get_interests():
    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()
    return sm.get_interests_config()

@app.post("/api/interests")
async def save_interests(request: Request):
    data = await request.json()
    interests = data.get("interests", [])
    max_topics = data.get("max_topics", 20)
    try:
        max_topics = int(max_topics)
    except Exception:
        max_topics = 20
    from agents.scout_agent.tools.source_manager_tool import SourceManagerTool
    sm = SourceManagerTool()
    sm.set_interests_config(interests, max_topics)
    return {"status": "success", "interests": interests, "max_topics": max_topics}

@app.get("/api/memory/stats")
async def get_memory_stats():
    """Returns real-time memory usage statistics with real context window from active model."""
    try:
        from agents.memory_agent.agent import get_memory_manager
        import httpx
        
        manager = get_memory_manager()
        
        # ── 1. Get active model name ──
        from config.config import get_active_profile
        from utils.model_router import get_model_router
        import json as json_mod
        
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "config.json")
        with open(config_path) as f:
            cfg = json_mod.load(f)
        
        mode = cfg["model_config"]["mode"]
        model_name = cfg["model_config"].get("local_model", "")
        profile = get_active_profile()
        
        if not model_name:
            model_name = profile.get("model_name", "unknown")
        
        # ── 2. Get REAL context window from Ollama ──
        context_window = 4096  # fallback
        is_local = mode in ("local_only", "hybrid")
        
        if is_local:
            try:
                async with httpx.AsyncClient(timeout=3) as client:
                    resp = await client.post(
                        "http://localhost:11434/api/show",
                        json={"name": model_name}
                    )
                    if resp.status_code == 200:
                        model_info = resp.json().get("model_info", {})
                        # Search for context_length in model_info keys
                        for key, val in model_info.items():
                            if "context_length" in key:
                                context_window = int(val)
                                break
            except Exception:
                # Known context windows fallback
                KNOWN_CTX = {
                    "qwen3:4b": 32768,
                    "qwen2.5:3b": 32768,
                    "qwen2.5-coder:3b": 32768,
                    "phi3:3.8b": 4096,
                    "gemma4": 32768,
                    "llama3.2": 131072,
                    "granite4": 8192,
                    "tinyllama": 2048,
                }
                for k, v in KNOWN_CTX.items():
                    if k in model_name:
                        context_window = v
                        break
        else:
            # API model context windows
            API_CTX = {
                "gemini": 1000000,
                "gpt-4": 128000,
                "gpt-3.5": 16384,
                "claude": 200000,
                "llama": 131072,
            }
            api_model = cfg["model_config"].get("api_model", "")
            for k, v in API_CTX.items():
                if k in api_model.lower():
                    context_window = v
                    break
        
        # ── 3. Count REAL tokens from actual memory content ──
        stats = manager.get_memory_stats()
        
        # Get actual text content sizes
        semantic_col = manager.collections.get("semantic")
        episodic_col = manager.collections.get("episodic")
        prefs_col = manager.collections.get("preferences")
        
        def count_collection_tokens(col):
            """Estimate tokens from actual stored documents (1 token ≈ 4 chars)."""
            if not col or col.count() == 0:
                return 0
            try:
                all_docs = col.get()
                total_chars = sum(len(d) for d in all_docs.get("documents", []))
                return total_chars // 4
            except:
                return 0
        
        semantic_tokens = count_collection_tokens(semantic_col)
        episodic_tokens = count_collection_tokens(episodic_col)
        prefs_tokens = count_collection_tokens(prefs_col)
        
        # Buffer tokens (from actual in-memory content)
        buffer = manager.get_conversation_buffer()
        buffer_tokens = sum(len(m) for m in buffer) // 4
        
        # System prompt baseline (measured from actual chat_node system prompt)
        system_prompt_tokens = 85  # actual system prompt is ~340 chars
        
        # Counts
        semantic_count = stats.get("semantic", {}).get("count", 0)
        episodic_count = stats.get("episodic", {}).get("count", 0)
        prefs_count = stats.get("preferences", {}).get("count", 0)
        buffer_turns = stats.get("conversation_buffer", {}).get("count", 0)
        
        # Total
        used_tokens = system_prompt_tokens + semantic_tokens + episodic_tokens + prefs_tokens + buffer_tokens
        free_tokens = max(0, context_window - used_tokens)
        usage_pct = round((used_tokens / context_window) * 100, 1) if context_window > 0 else 0
        
        return {
            "model_name": model_name,
            "mode": mode,
            "context_window": context_window,
            "semantic": {"count": semantic_count, "max": 500, "tokens": semantic_tokens},
            "episodic": {"count": episodic_count, "max": 1000, "tokens": episodic_tokens},
            "preferences": {"count": prefs_count, "max": 100, "tokens": prefs_tokens},
            "buffer": {"turns": buffer_turns, "tokens": buffer_tokens},
            "system_prompt": {"tokens": system_prompt_tokens},
            "used_tokens": used_tokens,
            "free_tokens": free_tokens,
            "usage_percent": usage_pct
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"error": str(e)}

@app.post("/api/memory/compact")
async def compact_memory():
    """Compacts memory by clearing conversation buffer and working memory."""
    try:
        from agents.memory_agent.agent import get_memory_manager
        manager = get_memory_manager()
        
        # Clear conversation buffer
        manager.clear_buffer()
        
        # Clear working memory collection
        working = manager.collections.get("working")
        if working and working.count() > 0:
            all_items = working.get()
            if all_items["ids"]:
                working.delete(ids=all_items["ids"])
        
        return {"status": "success", "message": "Context compacted successfully."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ─── Task Planner API ─────────────────────────────────────────────
@app.post("/api/tasks/generate")
async def generate_task_plan(request: Request):
    """Takes a list of task descriptions and preserves them as entered."""
    data = await request.json()
    tasks_text = data.get("tasks", [])
    
    if not tasks_text:
        return JSONResponse(status_code=400, content={"error": "No tasks provided"})
    
    from agents.services.task_runner.engine import TaskExecutionEngine
    
    all_tasks = []
    for task_item in tasks_text:
        normalized = normalize_task_payload(task_item)
        if normalized.get("title"):
            all_tasks.append(normalized)
    
    # Create the MD file
    engine = TaskExecutionEngine()
    title = all_tasks[0]["title"] if len(all_tasks) == 1 else f"Task Plan ({len(all_tasks)} tasks)"
    filepath = engine.generate_md(title, all_tasks, "web")
    
    return {
        "tasks": all_tasks,
        "filepath": filepath,
        "id": os.path.basename(filepath).replace(".md", "")
    }


@app.post("/api/tasks/preview")
async def preview_project(request: Request):
    """Preview a single project: accepts {project: {title, subtasks, attachments}}.
    Uses LLM to expand subtasks when enabled; otherwise returns the input unchanged."""
    data = await request.json()
    project = data.get("project")
    edit_instruction = (data.get("edit_instruction") or "").strip()
    if not project or not project.get("title"):
        return JSONResponse(status_code=400, content={"error": "No project provided"})

    # If LLM summarizer/expander enabled, attempt to expand subtasks
    use_llm = os.environ.get('ENABLE_LLM_SUMMARIZER', '1') in ('1', 'true', 'True')
    expanded = None

    # Targeted rewrite mode: rewrite only user-selected points (e.g. 2:, 2.1:)
    if edit_instruction:
        def llm_rewrite_one(old_title: str, user_comment: str) -> str:
            if not use_llm:
                return f"{old_title} ({user_comment})"
            try:
                from utils.llm import chat
                prompt = f"""
                Rewrite exactly one task title based on user intent.
                Keep it concise and actionable.
                Do not change other tasks.

                Original task: {old_title}
                User comment: {user_comment}

                Return only the rewritten task title (single line).
                """
                res = chat(prompt, system="Task Rewriter", agent_name="ProjectPointRewrite")
                if isinstance(res, str) and res.strip():
                    first = res.strip().splitlines()[0].strip()
                    if first:
                        return first
            except Exception:
                pass
            return f"{old_title} ({user_comment})"

        rewritten, applied_paths = apply_targeted_rewrite(project, edit_instruction, llm_rewrite_one)
        return {"project": rewritten, "applied_paths": applied_paths}

    if use_llm:
        try:
            from utils.llm import chat
            prompt = f"""
            You are a concise task expander. Given a project title and optional short subtasks,
            expand each subtask into clear executable steps (up to 6), keeping the original
            wording and hierarchy. Return JSON object:
            {{ "title": "...", "subtasks": ["step1", "step2", ...] }}

            Project: {project.get('title')}
            Current subtasks: {project.get('subtasks', [])}
            """
            resp = chat(prompt, system="Task Expander", agent_name="ProjectPreview")
            if isinstance(resp, str) and resp.strip():
                import re as _re
                m = _re.search(r'\{.*\}', resp, _re.DOTALL)
                jtxt = m.group() if m else resp
                try:
                    expanded = json.loads(jtxt)
                except Exception:
                    expanded = None
        except Exception:
            expanded = None

    if not expanded:
        # Normalize into expected shape
        expanded = {
            "title": str(project.get('title')),
            "subtasks": project.get('subtasks', []) or [],
            "attachments": project.get('attachments', []) or []
        }

    return {"project": expanded}


@app.post("/api/tasks/commit")
async def commit_project(request: Request):
    """Append a project to an MD file. If filepath is not provided, create a new file.
    Expects { project: {...}, filepath: optional }
    Returns {status:'ok', filepath: '...'}"""
    data = await request.json()
    project = data.get('project')
    filepath = data.get('filepath')
    title = data.get('plan_title') or (project.get('title') if isinstance(project, dict) else 'Plan')

    engine = TaskExecutionEngine()
    try:
        if not filepath:
            filepath = engine.create_empty_md(title, channel='web')

        ok = engine.append_project_to_md(filepath, project)
        if not ok:
            # If file doesn't exist or append failed, try to recreate and append again
            try:
                filepath = engine.create_empty_md(title, channel='web')
                ok = engine.append_project_to_md(filepath, project)
            except Exception as e:
                logging.exception('Retry append_project_to_md failed')
                return JSONResponse(status_code=500, content={"error": "Failed to append project after retry", "exception": str(e)})

        if not ok:
            return JSONResponse(status_code=500, content={"error": "Failed to append project (unknown)"})

        return {"status": "ok", "filepath": filepath}
    except Exception as exc:
        logging.exception('commit_project error')
        return JSONResponse(status_code=500, content={"error": "commit_project exception", "exception": str(exc)})

@app.get("/api/tasks/list")
async def list_task_plans():
    engine = TaskExecutionEngine()
    files = [f for f in os.listdir(engine.tasks_dir) if f.endswith('.md')]
    plans = []
    for f in sorted(files, reverse=True):
        data = engine.parse_md(os.path.join(engine.tasks_dir, f))
        plans.append(data)
    return {"plans": plans}

@app.post("/api/tasks/update")
async def update_task_plan(request: Request):
    """Updates the MD file with modified tasks structure."""
    data = await request.json()
    filepath = data.get("filepath")
    tasks = data.get("tasks", [])
    
    if not filepath or not os.path.exists(filepath):
        return JSONResponse(status_code=404, content={"error": "Plan file not found"})
    
    engine = TaskExecutionEngine()
    
    # Read existing frontmatter
    existing = engine.parse_md(filepath)
    
    # Regenerate the file content with updated tasks
    from datetime import datetime as dt_mod
    now_str = dt_mod.now().strftime("%Y-%m-%d %H:%M:%S")
    
    content = f"""---
id: {existing.get('id', '')}
title: {existing.get('title', '')}
created_at: {now_str}
status: {existing.get('status', 'pending')}
approved_at: null
channel: {existing.get('channel', 'web')}
---

# {existing.get('title', '')}

## المهام

"""
    def attachments_comment(attachments):
        if not attachments:
            return ""
        try:
            return f" <!-- attachments: {json.dumps(attachments, ensure_ascii=False)} -->"
        except Exception:
            return ""

    for task in tasks:
        main_title = task.get("title", "Untitled")
        content += f"- [ ] **{main_title}** `[pending]`{attachments_comment(task.get('attachments', []))}\n"
        for sub in task.get("subtasks", []):
            if isinstance(sub, dict):
                sub_title = sub.get("title", "")
                sub_attachments = sub.get("attachments", [])
            else:
                sub_title = sub
                sub_attachments = []
            content += f"  - [ ] {sub_title} `[pending]`{attachments_comment(sub_attachments)}\n"
        content += "\n"

    content += """## سجل التنفيذ

| الوقت | المهمة | الحالة |
|-------|--------|--------|
| — | — | — |
"""
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)
    
    return {"status": "success", "tasks": tasks}

@app.post("/api/tasks/approve")
async def approve_task_plan(request: Request, background_tasks: BackgroundTasks):
    """Approves and starts executing a task plan."""
    data = await request.json()
    filepath = data.get("filepath")
    
    if not filepath or not os.path.exists(filepath):
        return JSONResponse(status_code=404, content={"error": "Plan file not found"})
    
    engine = TaskExecutionEngine()
    engine.approve(filepath)
    
    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "pending", "state": {}, "reply": "", "events": []}
    
    async def run_task_execution(jid):
        jobs[jid]["status"] = "running"
        progress_log = []
        
        def on_step_done(step_info):
            status = step_info["status"]
            title = step_info["title"]
            icon = "⏳" if status == "running" else "✅" if status == "done" else "❌"
            msg = f"{icon} {title} ({status})"
            progress_log.append(msg)
            jobs[jid]["events"].append({
                "event": "progress",
                "data": json.dumps({"step": title, "status": status, "current_action": msg})
            })
        
        result = await engine.execute(filepath, on_step_done)
        
        reply = f"✅ **Task Plan Complete**\n\nDone: {result['done']}/{result['total']}\nFailed: {result['failed']}/{result['total']}"
        if progress_log:
            reply += "\n\n**Log:**\n" + "\n".join(progress_log)
        
        jobs[jid]["status"] = "completed"
        jobs[jid]["reply"] = reply
        jobs[jid]["state"] = {"intent": "task_execution", "filepath": filepath}
    
    background_tasks.add_task(run_task_execution, job_id)
    return {"job_id": job_id, "status": "started"}


@app.post("/api/tasks/upload")
async def upload_task_attachment(
    file: UploadFile = File(...),
    project_id: str = Form("default"),
    task_id: str = Form(None),
):
    """Upload a file and store it under data/uploads/<project_id>/<task_id>/
    Returns JSON with `stored_path` and a public url under `/data/uploads`.
    """
    try:
        # Security: enforce allowed extensions and max size
        ALLOWED_EXTS = {'.txt', '.md', '.pdf', '.docx', '.doc', '.png', '.jpg', '.jpeg', '.gif', '.csv', '.xlsx', '.pptx'}
        MAX_MB = int(os.environ.get('MAX_UPLOAD_MB', '20'))
        MAX_BYTES = MAX_MB * 1024 * 1024
        from config.config import get_uploads_dir
        from pathlib import Path

        uploads_dir = get_uploads_dir()
        # Normalize inputs
        proj = project_id or "default"
        tid = task_id or "unassigned"

        target_dir = uploads_dir / str(proj) / str(tid)
        target_dir.mkdir(parents=True, exist_ok=True)

        # Sanitize filename
        filename = os.path.basename(file.filename or "upload")
        safe_name = filename.replace("..", "_").replace('/', '_').replace('\\', '_')
        dest_path = target_dir / safe_name

        contents = await file.read()
        if len(contents) > MAX_BYTES:
            return JSONResponse(status_code=413, content={"error": f"File too large (max {MAX_MB} MB)"})

        ext = os.path.splitext(safe_name)[1].lower()
        if ext not in ALLOWED_EXTS:
            return JSONResponse(status_code=400, content={"error": f"File type not allowed: {ext}"})

        with open(dest_path, "wb") as out_f:
            out_f.write(contents)

        # Build a public url (served from /data/uploads)
        public_url = "/data/uploads/" + "/".join([str(proj), str(tid), safe_name])

        return {
            "status": "ok",
            "filename": safe_name,
            "stored_path": str(dest_path),
            "url": public_url
        }
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

# ── Presentation API Endpoints ─────────────────────────
from pydantic import BaseModel
class PresentationPreviewRequest(BaseModel):
    user_request: str

class PresentationRenderRequest(BaseModel):
    slides_json: dict
    template: str
    export_format: str

@app.post("/api/presentation/preview")
async def presentation_preview(req: PresentationPreviewRequest):
    try:
        from agents.presentation_agent.agent import PresentationAgent
        agent = PresentationAgent()
        result = await agent.generate_presentation(req.user_request)
        return result
    except Exception as e:
        logger.error(f"Presentation preview error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.post("/api/presentation/render")
async def presentation_render(req: PresentationRenderRequest):
    try:
        from agents.presentation_agent.agent import PresentationAgent
        agent = PresentationAgent()
        result = agent.render_final(req.slides_json, req.template, req.export_format)
        return result
    except Exception as e:
        logger.error(f"Presentation render error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/presentation/download/{filename}")
async def presentation_download(filename: str):
    from fastapi.responses import FileResponse
    import os
    base_dir = os.path.dirname(os.path.dirname(__file__))
    file_path = os.path.join(base_dir, "outputs", "presentations", filename)
    if os.path.exists(file_path):
        return FileResponse(file_path)
    return JSONResponse(status_code=404, content={"error": "File not found"})

# Mount Static UI

import os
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
            
    asyncio.create_task(_prewarm())
