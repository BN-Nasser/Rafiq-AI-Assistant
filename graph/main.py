#!/usr/bin/env python3
"""
main.py — Rafiq AI Assistant Entry Point
Starts the FastAPI server + Telegram Polling + Email Monitor as background services.
"""
import os
import sys
import json
import signal
import asyncio
import logging
import threading
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

# Load environment variables globally
from dotenv import load_dotenv
load_dotenv(BASE_DIR / "config" / "envs" / "services.env")

# Suppress noisy logs
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["CHROMA_TELEMETRY_ENABLED"] = "False"
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
PID_FILE = BASE_DIR / "rafiq.pid"
CONFIG_PATH = BASE_DIR / "config" / "config.json"

# Logging setup
# Clear existing handlers to prevent double logging in threads
logging.root.handlers.clear()
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(name)s] %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.FileHandler(LOG_DIR / "rafiq.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("Rafiq")
WA_BRIDGE_PROCESS = None

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("chromadb").setLevel(logging.ERROR)
logging.getLogger("chromadb.telemetry").setLevel(logging.CRITICAL)
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
logging.getLogger("posthog").setLevel(logging.CRITICAL)
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
logging.getLogger("googleapiclient").setLevel(logging.ERROR)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("google_genai").setLevel(logging.WARNING)
logging.getLogger("google_genai.models").setLevel(logging.WARNING)


def load_config():
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def write_pid():
    """Write current PID so rafiq.py can find us."""
    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(os.getpid()))


def remove_pid():
    if PID_FILE.exists():
        PID_FILE.unlink()


# ─── Telegram Polling ────────────────────────────────────────────
async def start_telegram_polling(config):
    """Long-polling loop for Telegram Bot API."""
    from dotenv import dotenv_values
    env = dotenv_values(BASE_DIR / "config" / "envs" / "services.env")
    token = env.get("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
    allowed = env.get("TELEGRAM_ALLOWED_USERS", "")

    if not token:
        logger.warning("Telegram: No BOT_TOKEN found. Skipping.")
        return

    import httpx
    base_url = f"https://api.telegram.org/bot{token}"
    offset = 0
    retry_wait = 5

    if not allowed:
        logger.warning("Telegram: TELEGRAM_ALLOWED_USERS is empty - ALL messages will be ignored (fail closed).")
    logger.info("Telegram: Polling started.")

    async with httpx.AsyncClient(timeout=60) as client:
        while True:
            try:
                resp = await client.get(f"{base_url}/getUpdates", params={"offset": offset, "timeout": 30})
                data = resp.json()
                if not data.get("ok"):
                    logger.error(f"Telegram API error: {data}")
                    await asyncio.sleep(5)
                    continue

                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    asyncio.create_task(handle_telegram_update(update, token, allowed))

            except httpx.ReadTimeout:
                continue  # Normal for long-polling
            except Exception as e:
                logger.error(f"Telegram poll error: {e}")
                # Exponential backoff to avoid log spam
                retry_wait = min(retry_wait * 2, 60)
                await asyncio.sleep(retry_wait)
            else:
                retry_wait = 5


async def handle_telegram_update(update, token, allowed_users):
    """Process a single Telegram update through the Rafiq pipeline."""
    try:
        from integrations.channel_adapter import from_telegram, send_response, send_typing
        from graph.pipeline import build_pipeline
        import uuid

        std_input = from_telegram(update)

        # Security: only configured users may drive the assistant.
        # Fail closed: an empty allowlist blocks everyone.
        allowed_list = [u.strip() for u in (allowed_users or "").split(",") if u.strip()]
        if std_input.sender_id not in allowed_list:
            logger.warning(f"Telegram: Unauthorized user {std_input.sender_id}")
            return

        # Immediately show "typing..." so user knows Rafiq is working
        import asyncio
        typing_active = True
        
        async def keep_typing():
            while typing_active:
                await send_typing("telegram", std_input.sender_id)
                await asyncio.sleep(4) # Telegram typing expires every 5s
                
        typing_task = asyncio.create_task(keep_typing())

        try:
            # Voice handling
            if std_input.is_voice:
                from integrations.telegram.sender import download_file
                from agents.tools.voice.stt import transcribe_audio
                temp_voice = f"data/uploads/voice_{uuid.uuid4().hex}.ogg"
                if await download_file(std_input.files[0]["file_id"], temp_voice):
                    text = transcribe_audio(temp_voice)
                    std_input.user_input = text
                    logger.info(f"Voice transcribed: {text[:50]}...")

            from graph.state_factory import create_initial_state
            pipeline = build_pipeline()
            initial_state = create_initial_state(
                user_input=std_input.user_input,
                sender_id=std_input.sender_id,
                channel="telegram",
                has_files=std_input.has_files,
                uploaded_files=std_input.files,
                is_voice_call=std_input.is_voice
            )
            result = await pipeline.ainvoke(initial_state)

            # Voice output
            if std_input.is_voice:
                from agents.tools.voice.tts import text_to_speech
                voice_path = f"data/reports/reply_{uuid.uuid4().hex}.mp3"
                pref_voice = result.get("preferred_voice", "default")
                await text_to_speech(result.get("chat_reply", ""), voice_path, voice_profile=pref_voice)
                result["voice_reply_path"] = voice_path

            await send_response(result, "telegram", std_input.sender_id)
            logger.info(f"Telegram: Replied to {std_input.sender_id}")
            
        finally:
            typing_active = False
            typing_task.cancel()

    except Exception as e:
        logger.error(f"Telegram handler error: {e}", exc_info=True)


# FastAPI Server (in thread)
def start_api_server():
    """Run uvicorn in a separate thread."""
    import uvicorn
    uvicorn.run(
        "config.server:app",
        host="0.0.0.0",
        port=8000,
        log_level="warning",
        reload=False
    )


# Email Monitor
def start_email_monitor(config):
    """Start email monitoring in background thread."""
    channels = config.get("channels", {})
    if not channels.get("email"):
        return
    try:
        from agents.email_agent.tools.email_monitor import get_email_monitor
        monitor = get_email_monitor()
        monitor.start_monitoring()
        logger.info("Email: Monitor started.")
    except Exception as e:
        logger.warning(f"Email monitor failed to start: {e}")


# WhatsApp Bridge
async def start_whatsapp_bridge(config):
    """Starts the whatsapp-web.js node server in a persistent restart loop."""
    channels = config.get("channels", {})
    if not channels.get("whatsapp"):
        return
    
    whatsapp_dir = BASE_DIR / "integrations" / "whatsapp"
    if not (whatsapp_dir / "server.js").exists():
        logger.warning("WhatsApp: server.js not found. Cannot start bridge.")
        return

    import subprocess
    import httpx
    
    global WA_BRIDGE_PROCESS
    
    while True:
        logger.info("WhatsApp: Starting NodeJS bridge...")
        try:
            # Clean stale orphan bridge processes
            subprocess.run(["pkill", "-f", "node server.js"], check=False)
            await asyncio.sleep(0.5)

            # Check if node is installed
            check_proc = await asyncio.create_subprocess_exec("node", "-v", stdout=asyncio.subprocess.PIPE)
            await check_proc.wait()
            if check_proc.returncode != 0:
                logger.error("WhatsApp: 'node' command not found. Please install Node.js.")
                return
            
            # Start the node server as an async subprocess
            process = await asyncio.create_subprocess_exec(
                "node", "server.js",
                cwd=whatsapp_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT
            )
            WA_BRIDGE_PROCESS = process
            
            # Read output and monitor status
            while True:
                line = await process.stdout.readline()
                if not line:
                    break # Process exited
                msg = line.decode('utf-8', errors='replace').strip()
                if msg:
                    # Print everything to terminal for now to debug
                    print(f"[WA-Bridge] {msg}", flush=True)
                    
                    if any(k in msg for k in ["QR", "SCAN", "ready!", "Initialization Error", "Authentication failed"]):
                        logger.info(f"WhatsApp Bridge: {msg}")
                    
                    if "WhatsApp Client is ready!" in msg:
                        logger.info("WhatsApp: Connection established and ready.")
            
            # If we reach here, the process exited
            rc = await process.wait()
            logger.warning(f"WhatsApp: Bridge process exited with code {rc}. Restarting in 5s...")
            await asyncio.sleep(5)
                
        except Exception as e:
            logger.error(f"WhatsApp Bridge Manager error: {e}")
            await asyncio.sleep(10)


# Main Orchestrator
def _prewarm_memory():
    """Pre-load ChromaDB + SentenceTransformers at startup so first message is fast."""
    try:
        from agents.memory_agent.agent import get_memory_manager
        get_memory_manager()
        logger.info("Memory: Pre-warmed (ChromaDB + Embeddings ready).")
    except Exception as e:
        logger.warning(f"Memory pre-warm failed (non-critical): {e}")


def _run_migrations():
    """Ensure database schema is created and migrated before startup."""
    try:
        from database.migrate import migrate
        logger.info("Database: Running schema migrations...")
        migrate()
        logger.info("Database: Schema migrations completed successfully.")
    except Exception as e:
        logger.warning(f"Database: Migration failed (non-critical): {e}")


async def run_all():
    config = load_config()
    channels = config.get("channels", {})

    logger.info("Rafiq AI Assistant — Starting")
    
    # Run database migrations first to ensure all tables exist
    _run_migrations()

    # 0. Pre-warm memory (loads ChromaDB + SentenceTransformers once)
    threading.Thread(target=_prewarm_memory, daemon=True).start()

    # 1. Start FastAPI server in background thread
    api_thread = threading.Thread(target=start_api_server, daemon=True)
    api_thread.start()
    logger.info("API Server: Started on http://localhost:8000")

    # 2. Start Email Monitor (if enabled)
    if channels.get("email"):
        start_email_monitor(config)

    # 3. Start Telegram Polling (if enabled)
    tasks = []
    if channels.get("telegram"):
        tasks.append(asyncio.create_task(start_telegram_polling(config)))
        
    # 4. Start WhatsApp Bridge (if enabled)
    if channels.get("whatsapp"):
        tasks.append(asyncio.create_task(start_whatsapp_bridge(config)))

    # 5. Start Discord Bot (if enabled or token configured)
    if channels.get("discord") or os.getenv("DISCORD_BOT_TOKEN"):
        from integrations.new_channels import start_discord_bot
        tasks.append(asyncio.create_task(start_discord_bot(config)))

    # 6. Start Slack Bot (if enabled or token configured)
    if channels.get("slack") or os.getenv("SLACK_BOT_TOKEN"):
        from integrations.new_channels import start_slack_bot
        tasks.append(asyncio.create_task(start_slack_bot(config)))

    # 4. Keep running
    active = [k for k, v in channels.items() if v]
    logger.info(f"Active channels: {', '.join(active) if active else 'Web UI only'}")
    logger.info("Rafiq is running. Press Ctrl+C to stop.")

    if tasks:
        await asyncio.gather(*tasks)
    else:
        # No channel tasks, just keep alive for API server
        while True:
            await asyncio.sleep(3600)


def shutdown(sig, frame):
    logger.info("Shutting down Rafiq...")
    global WA_BRIDGE_PROCESS
    if WA_BRIDGE_PROCESS and WA_BRIDGE_PROCESS.returncode is None:
        try:
            WA_BRIDGE_PROCESS.terminate()
        except Exception:
            pass
    remove_pid()
    sys.exit(0)


def main():
    write_pid()
    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        asyncio.run(run_all())
    except KeyboardInterrupt:
        shutdown(None, None)


if __name__ == "__main__":
    main()
