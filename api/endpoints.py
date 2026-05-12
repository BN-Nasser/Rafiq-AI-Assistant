from fastapi import APIRouter, Form, BackgroundTasks, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
import uuid
import os
import logging

logger = logging.getLogger(__name__)

from agents.file_agent.agent import analyze_file
from agents.file_agent.tools.eda_engine import run_eda

router = APIRouter()

task_status = {}

class EDARequest(BaseModel):
    file_path: str
    target_col: Optional[str] = None
    feature_cols: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None


class SendDraftRequest(BaseModel):
    edited_body: Optional[str] = None


class ComposeEmailRequest(BaseModel):
    to: str
    subject: str
    body: str
    cc: Optional[str] = None
    bcc: Optional[str] = None


class ReplyEmailRequest(BaseModel):
    message_id: str
    thread_id: str
    to: str
    subject: str
    body: str
    in_reply_to: Optional[str] = None


class ContactUpsertRequest(BaseModel):
    email: str
    name: Optional[str] = ""
    notes: Optional[str] = ""


class KnowledgeTextRequest(BaseModel):
    title: Optional[str] = ""
    content: str
    source: Optional[str] = ""


class EmailSettingsRequest(BaseModel):
    signature: Optional[str] = ""
    default_from_name: Optional[str] = ""
    reply_style: Optional[str] = "professional"
    auto_mark_read: Optional[bool] = True
    pinned_labels: Optional[List[str]] = None


class BlockSenderRequest(BaseModel):
    email: str
    reason: Optional[str] = ""


class AIRuleRequest(BaseModel):
    name: str
    instruction: str
    action: Optional[str] = "label"
    target: Optional[str] = ""

@router.post("/api/file/analyze")
async def api_file_analyze(
    file_path: str = Form(...),
    message: str = Form(""),
    intent_detail: str = Form("menu")
):
    result = analyze_file(file_path, intent_detail)
    
    return {
        "status": "success",
        "ui_component": result.ui_component,
        "meta": result.meta.__dict__ if result.meta else None,
        "eda": result.eda.__dict__ if result.eda else None,
        "pdf": result.pdf.__dict__ if result.pdf else None,
        "error": result.error
    }

def process_eda_task(task_id: str, df, target, features, config):
    task_status[task_id] = {"current_step": "Initializing", "progress_pct": 10, "is_done": False, "result": None}
    try:
        task_status[task_id]["current_step"] = "Calculating Statistics"
        task_status[task_id]["progress_pct"] = 40
        
        task_status[task_id]["current_step"] = "Detecting Insights"
        task_status[task_id]["progress_pct"] = 70
        
        res = run_eda(df, target, features, config)
        
        task_status[task_id]["current_step"] = "Complete"
        task_status[task_id]["progress_pct"] = 100
        task_status[task_id]["is_done"] = True
        task_status[task_id]["result"] = res.__dict__
    except Exception as e:
        task_status[task_id]["is_done"] = True
        task_status[task_id]["error"] = str(e)

@router.post("/api/file/eda/run")
async def api_file_eda_run(req: EDARequest, background_tasks: BackgroundTasks):
    import pandas as pd
    task_id = str(uuid.uuid4())
    
    try:
        df = pd.read_csv(req.file_path) if req.file_path.endswith('.csv') else pd.read_excel(req.file_path)
    except Exception as e:
        return {"error": str(e)}
        
    task_status[task_id] = {"current_step": "Queued", "progress_pct": 0, "is_done": False}
    background_tasks.add_task(process_eda_task, task_id, df, req.target_col, req.feature_cols, req.config)
    
    return {"task_id": task_id, "status": "started"}

@router.post("/api/chat/telegram")
async def api_chat_telegram(update: Dict[str, Any], background_tasks: BackgroundTasks):
    from integrations.channel_adapter import from_telegram, send_response, send_typing
    from graph.pipeline import build_pipeline
    import uuid
    
    std_input = from_telegram(update)
    
    # ⚡ Immediately show "typing..." in Telegram
    await send_typing("telegram", std_input.sender_id)
    
    async def run_flow():
        # Handle Voice Input
        if std_input.is_voice:
            from integrations.telegram.sender import download_file
            from agents.tools.voice.stt import transcribe_audio
            
            temp_voice = f"data/uploads/voice_{uuid.uuid4().hex}.ogg"
            if await download_file(std_input.files[0]["file_id"], temp_voice):
                text = transcribe_audio(temp_voice)
                std_input.user_input = text
                logger.info(f"Transcribed Voice: {text}")

        pipeline = build_pipeline()
        initial_state = {
            "user_input": std_input.user_input,
            "sender_id": std_input.sender_id,
            "channel": "telegram",
            "has_files": std_input.has_files,
            "uploaded_files": std_input.files
        }
        result = await pipeline.ainvoke(initial_state)
        
        # Handle Voice Output
        if std_input.is_voice:
            from agents.tools.voice.tts import text_to_speech
            voice_reply_path = f"data/reports/reply_{uuid.uuid4().hex}.mp3"
            await text_to_speech(result.get("chat_reply", ""), voice_reply_path)
            result["voice_reply_path"] = voice_reply_path

        await send_response(result, "telegram", std_input.sender_id)

    background_tasks.add_task(run_flow)
    return {"status": "processing"}

@router.post("/api/chat/whatsapp")
async def api_chat_whatsapp(payload: Dict[str, Any], background_tasks: BackgroundTasks):
    from integrations.channel_adapter import from_whatsapp, send_response, send_typing, materialize_whatsapp_uploads
    from graph.pipeline import build_pipeline
    
    std_input = from_whatsapp(payload)
    
    # ⚡ Immediately show "typing..." in WhatsApp
    await send_typing("whatsapp", std_input.sender_id)
    
    async def run_flow():
        # Keep sending typing every 10s for long operations
        import asyncio
        typing_active = True
        
        async def keep_typing():
            while typing_active:
                await send_typing("whatsapp", std_input.sender_id)
                await asyncio.sleep(10)
        
        typing_task = asyncio.create_task(keep_typing())
        
        try:
            materialize_whatsapp_uploads(std_input)
            pipeline = build_pipeline()
            initial_state = {
                "user_input": std_input.user_input,
                "sender_id": std_input.sender_id,
                "channel": "whatsapp",
                "has_files": std_input.has_files,
                "uploaded_files": std_input.files
            }
            result = await pipeline.ainvoke(initial_state)
            await send_response(result, "whatsapp", std_input.sender_id)
        finally:
            typing_active = False
            typing_task.cancel()

    background_tasks.add_task(run_flow)
    return {"status": "processing"}


# Memory stats moved to config/server.py (with real token counting)
# User requested new stats in endpoints.py:

@router.get("/api/memory/stats")
async def memory_stats():
    """Returns current memory system statistics."""
    import chromadb
    try:
        client = chromadb.PersistentClient(path="data/memory")
        stats = {}
        for col in client.list_collections():
            c = client.get_collection(col.name)
            count = c.count()
            stats[col.name] = {"count": count}

            # Get importance distribution for semantic
            if col.name == "rafiq_semantic" and count > 0:
                all_meta = c.get(
                    include=["metadatas"]
                )["metadatas"]
                dist = {1:0, 2:0, 3:0, 4:0, 5:0}
                for m in all_meta:
                    imp = m.get("importance", 3)
                    dist[imp] = dist.get(imp, 0) + 1
                stats[col.name]["importance_dist"] = dist

        return {"status": "ok", "collections": stats}
    except Exception as e:
        return {"status": "error", "error": str(e)}

@router.get("/api/memory/preferences")
async def api_memory_preferences():
    from agents.memory_agent.agent import get_memory_manager
    manager = get_memory_manager()
    return manager.recall_preferences()

@router.delete("/api/memory/clear/{collection_key}")
async def api_memory_clear(collection_key: str):
    from agents.memory_agent.agent import get_memory_manager
    from agents.memory_agent.tools.collections import COLLECTIONS
    manager = get_memory_manager()
    
    count = 0
    if collection_key == "all":
        for key in COLLECTIONS:
            c = manager.collections[key]
            items = c.get()
            if items["ids"]:
                c.delete(ids=items["ids"])
                count += len(items["ids"])
    elif collection_key in manager.collections:
        c = manager.collections[collection_key]
        items = c.get()
        if items["ids"]:
            c.delete(ids=items["ids"])
            count = len(items["ids"])
    else:
        return {"error": "Invalid collection key"}
        
    return {"status": "success", "deleted_count": count}

@router.get("/api/memory/profile")
async def get_profile():
    from agents.memory_agent.tools.user_profile import UserProfile
    return UserProfile().load()

@router.post("/api/memory/profile")
async def update_profile(data: dict):
    from agents.memory_agent.tools.user_profile import UserProfile
    up = UserProfile()
    profile = up.load()
    profile.update(data)
    up.save(profile)
    return {"status": "updated"}

@router.get("/api/memory/documents")
async def list_documents():
    """List all indexed documents."""
    from agents.memory_agent.tools.document_rag import DocumentRAG
    import chromadb
    client = chromadb.PersistentClient(path="data/memory")
    rag = DocumentRAG(client)
    return {"documents": rag.list_documents()}

@router.post("/api/memory/documents/index")
async def index_document(data: dict):
    """
    Manually index a file that's already on disk.
    Body: {"filepath": "...", "doc_name": "..."}
    """
    from agents.memory_agent.tools.document_rag import DocumentRAG
    import chromadb, os
    filepath = data.get("filepath", "")
    if not os.path.exists(filepath):
        return {"error": "File not found"}
    client = chromadb.PersistentClient(path="data/memory")
    rag = DocumentRAG(client)
    result = rag.index_file(
        filepath,
        data.get("doc_name", "")
    )
    return result

@router.delete("/api/memory/documents/{doc_id}")
async def delete_document(doc_id: str):
    """Remove a document from the RAG index."""
    from agents.memory_agent.tools.document_rag import DocumentRAG
    import chromadb
    client = chromadb.PersistentClient(path="data/memory")
    rag = DocumentRAG(client)
    success = rag.delete_document(doc_id)
    return {"deleted": success}

@router.get("/api/memory/stats")
async def memory_stats():
    """Full memory system statistics."""
    import chromadb
    from agents.memory_agent.tools.user_profile import UserProfile
    client = chromadb.PersistentClient(path="data/memory")
    stats = {"collections": {}, "profile": {}}

    for col in client.list_collections():
        c = client.get_collection(col.name)
        stats["collections"][col.name] = {
            "count": c.count()
        }

    stats["profile"] = UserProfile().load()
    return stats

@router.get("/api/file/eda/status/{task_id}")
async def api_file_eda_status(task_id: str):
    if task_id not in task_status:
        return {"error": "Task not found"}
    return task_status[task_id]

# --- Model Management Endpoints ---

@router.get("/api/models/status")
async def api_models_status():
    from utils.model_router import get_model_router
    return get_model_router().get_current_status()

@router.get("/api/integrations/whatsapp/qr")
async def api_integrations_whatsapp_qr():
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            res = await client.get("http://localhost:3001/status", timeout=5)
            return res.json()
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.post("/api/integrations/whatsapp/reset")
async def api_integrations_whatsapp_reset():
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            res = await client.post("http://localhost:3001/reset", timeout=5)
            return res.json()
    except Exception as e:
        return {"status": "error", "message": str(e)}

@router.post("/api/integrations/google/login")
async def api_integrations_google_login(background_tasks: BackgroundTasks):
    def authenticate_google():
        try:
            from agents.email_agent.agent import GmailClient
            client = GmailClient()
            client.authenticate()
        except Exception as e:
            print(f"Error during Google Auth: {e}")

    background_tasks.add_task(authenticate_google)
    return {"status": "started", "message": "Google Login flow started. Please check the browser window that just opened."}

@router.get("/api/integrations/github/login")
async def api_integrations_github_login():
    import os
    from fastapi.responses import RedirectResponse
    from dotenv import dotenv_values
    from pathlib import Path
    
    BASE_DIR = Path(__file__).parent.parent
    env_path = BASE_DIR / "config" / "envs" / "services.env"
    env = dotenv_values(env_path) if env_path.exists() else {}
    
    client_id = env.get("GITHUB_CLIENT_ID") or os.getenv("GITHUB_CLIENT_ID")
    if not client_id:
        return {"error": "GITHUB_CLIENT_ID not found in services.env. Please configure it in GitHub Developer settings first."}
        
    scope = "repo,user,read:org"
    url = f"https://github.com/login/oauth/authorize?client_id={client_id}&scope={scope}"
    return RedirectResponse(url)

@router.get("/api/integrations/github/callback")
async def api_integrations_github_callback(code: str):
    import os
    import httpx
    from dotenv import dotenv_values
    from pathlib import Path
    import json
    
    BASE_DIR = Path(__file__).parent.parent
    env_path = BASE_DIR / "config" / "envs" / "services.env"
    env = dotenv_values(env_path) if env_path.exists() else {}
    
    client_id = env.get("GITHUB_CLIENT_ID") or os.getenv("GITHUB_CLIENT_ID")
    client_secret = env.get("GITHUB_CLIENT_SECRET") or os.getenv("GITHUB_CLIENT_SECRET")
    
    if not client_id or not client_secret:
        return {"error": "GitHub credentials missing."}
        
    async with httpx.AsyncClient() as client:
        res = await client.post(
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code
            },
            headers={"Accept": "application/json"}
        )
        data = res.json()
        token = data.get("access_token")
        
        if token:
            # Save to services.env
            lines = []
            if env_path.exists():
                with open(env_path, "r") as f:
                    lines = f.readlines()
            
            found = False
            new_lines = []
            for line in lines:
                if line.startswith("GITHUB_TOKEN="):
                    new_lines.append(f"GITHUB_TOKEN={token}\n")
                    found = True
                else:
                    new_lines.append(line)
            
            if not found:
                new_lines.append(f"GITHUB_TOKEN={token}\n")
                
            with open(env_path, "w") as f:
                f.writelines(new_lines)
            
            os.environ["GITHUB_TOKEN"] = token
            
            # Simple success page
            from fastapi.responses import HTMLResponse
            return HTMLResponse("""
                <div style="font-family: sans-serif; text-align: center; padding: 50px; background: #0a0e27; color: white; height: 100vh;">
                    <h1 style="color: #00d2ff;">GitHub Connected!</h1>
                    <p>Rafiq has been successfully linked to your GitHub account.</p>
                    <p>You can close this window and return to the dashboard.</p>
                    <button onclick="window.close()" style="padding: 10px 20px; background: #00d2ff; border: none; border-radius: 5px; cursor: pointer;">Close Window</button>
                </div>
            """)
        else:
            return {"error": "Failed to obtain access token", "details": data}

@router.get("/api/models/local")
async def api_models_local():
    import urllib.request
    import json
    try:
        with urllib.request.urlopen("http://localhost:11434/api/tags", timeout=5) as response:
            data = json.load(response)
            models = [m["name"] for m in data.get("models", [])]
            return {"models": models}
    except Exception:
        # Fallback to config profiles if Ollama is unreachable
        from config.config import get_available_models
        return {"models": get_available_models(), "warning": "Ollama unreachable, showing profiles."}

@router.post("/api/models/config")
async def api_models_config(config: Dict[str, Any]):
    import json
    import os
    from utils.model_router import get_model_router
    
    config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config", "config.json")
    
    # Load existing config to merge
    with open(config_path, "r") as f:
        full_config = json.load(f)
    
    # Update model_config section
    full_config["model_config"].update(config)
    
    # Save back to file
    with open(config_path, "w") as f:
        json.dump(full_config, f, indent=2)
    
    # Re-initialize Singleton
    import utils.model_router
    utils.model_router._instance = None
    get_model_router()
    
    return {"success": True}

@router.post("/api/models/test-api")
async def api_models_test_api(req: Dict[str, Any]):
    from utils.model_router import ModelRouter
    import time
    
    # Create a temporary router for testing
    test_config = {
        "model_config": {
            "mode": "api_only",
            "api_provider": req.get("provider"),
            "api_model": req.get("model"),
            "api_key": req.get("api_key"),
            "task_routing": {}
        }
    }
    router_tester = ModelRouter(test_config)
    
    start_time = time.time()
    res = router_tester.validate_api_connection()
    latency = int((time.time() - start_time) * 1000)
    
    if res["success"]:
        return {"success": True, "latency_ms": latency, "response": res["response"]}
    else:
        return {"success": False, "error": res["error"]}

@router.get("/api/models/providers")
async def api_models_providers():
    from utils.model_router import SUPPORTED_API_PROVIDERS
    return SUPPORTED_API_PROVIDERS

# --- Computer Use & Code Execution ---

@router.post("/api/computer-use/confirm")
async def api_computer_use_confirm(session_id: str, confirmed: bool):
    # This would typically update the state of a running graph
    # For now, we simulate by returning the decision
    return {"session_id": session_id, "confirmed": confirmed}

@router.get("/api/computer-use/screenshot")
async def api_computer_use_screenshot():
    from agents.computer_use_agent.tools.screen import get_screenshot_base64
    return {"screenshot": get_screenshot_base64()}

@router.post("/api/code/execute")
async def api_code_execute(code: str, language: str = "python"):
    from agents.code_agent.tools.sandbox_manager import SandboxManager
    sm = SandboxManager()
    sid = sm.create_sandbox()
    res = sm.execute_in_sandbox(sid, code, language)
    sm.cleanup_sandbox(sid)
    return res

@router.get("/api/code/sandbox/status")
async def api_code_sandbox_status():
    import docker
    try:
        client = docker.from_env()
        containers = client.containers.list(filters={"label": "owner=rafiq"})
        return {"active_sandboxes": len(containers)}
    except:
        return {"active_sandboxes": 0, "error": "Docker not found"}


# ── Email Center ─────────────────────────────────────────────────────────────

def _ensure_email_connected() -> None:
    from pathlib import Path
    try:
        from agents.email_agent.agent import TOKEN_PATH
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not Path(TOKEN_PATH).exists():
        raise HTTPException(
            status_code=400,
            detail="Email is not connected yet. Run Google Login from Integrations.",
        )

@router.get("/api/email/today")
async def api_email_today(limit: int = 10):
    from pathlib import Path
    try:
        from agents.email_agent.agent import EmailAgent, TOKEN_PATH
    except Exception as e:
        return {"connected": False, "emails": [], "unread_count": 0, "error": str(e)}

    token_exists = Path(TOKEN_PATH).exists()
    if not token_exists:
        return {
            "connected": False,
            "emails": [],
            "unread_count": 0,
            "error": "Email is not connected yet. Run Google Login from Integrations.",
        }

    try:
        agent = EmailAgent()
        emails = agent.get_daily_emails_today(limit=max(1, min(int(limit), 50)))
        unread_count = sum(1 for e in emails if e.get("is_unread"))
        return {"connected": True, "emails": emails, "unread_count": unread_count}
    except Exception as e:
        return {"connected": True, "emails": [], "unread_count": 0, "error": str(e)}


@router.get("/api/email/drafts/pending")
async def api_email_pending_drafts():
    try:
        from agents.email_agent.agent import db_get_pending_drafts
        drafts = db_get_pending_drafts()
        return {"drafts": drafts}
    except Exception as e:
        return {"drafts": [], "error": str(e)}


@router.post("/api/email/drafts/{draft_id}/send")
async def api_email_send_draft(draft_id: str, req: SendDraftRequest):
    try:
        from agents.email_agent.agent import EmailAgent
        agent = EmailAgent()
        ok = agent.send_approved_draft(draft_id=draft_id, edited_body=req.edited_body)
        return {"ok": bool(ok)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@router.post("/api/email/drafts/{draft_id}/reject")
async def api_email_reject_draft(draft_id: str):
    try:
        from agents.email_agent.agent import EmailAgent
        agent = EmailAgent()
        agent.reject_draft(draft_id)
        return {"ok": True}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@router.get("/api/email/labels")
async def api_email_labels():
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    service = EmailService()
    return {"labels": service.list_labels()}


@router.get("/api/email/messages")
async def api_email_messages(
    folder: str = "inbox",
    q: str = "",
    limit: int = 25,
    page_token: Optional[str] = None,
):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    service = EmailService()
    return service.list_messages(folder=folder, q=q, limit=limit, page_token=page_token)


@router.get("/api/email/messages/{message_id}")
async def api_email_message(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    service = EmailService()
    return service.get_message(message_id)


@router.post("/api/email/messages/{message_id}/read")
async def api_email_mark_read(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    EmailService().mark_read(message_id)
    return {"ok": True}


@router.post("/api/email/messages/{message_id}/unread")
async def api_email_mark_unread(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    EmailService().mark_unread(message_id)
    return {"ok": True}


@router.post("/api/email/messages/{message_id}/star")
async def api_email_star(message_id: str, starred: bool = True):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    svc = EmailService()
    if starred:
        svc.star(message_id)
    else:
        svc.unstar(message_id)
    return {"ok": True}


@router.post("/api/email/messages/{message_id}/important")
async def api_email_important(message_id: str, important: bool = True):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    svc = EmailService()
    if important:
        svc.important(message_id)
    else:
        svc.unimportant(message_id)
    return {"ok": True}


@router.post("/api/email/messages/{message_id}/trash")
async def api_email_trash(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    EmailService().trash(message_id)
    return {"ok": True}


@router.post("/api/email/messages/{message_id}/untrash")
async def api_email_untrash(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    EmailService().untrash(message_id)
    return {"ok": True}


@router.delete("/api/email/messages/{message_id}")
async def api_email_delete(message_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    EmailService().delete(message_id)
    return {"ok": True}


@router.get("/api/email/messages/{message_id}/attachments/{attachment_id}")
async def api_email_attachment(message_id: str, attachment_id: str):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    svc = EmailService()
    data, filename, content_type = svc.download_attachment(
        message_id=message_id, attachment_id=attachment_id
    )
    headers = {"Content-Disposition": f"attachment; filename={filename}"}
    return StreamingResponse(iter([data]), media_type=content_type, headers=headers)


@router.post("/api/email/send")
async def api_email_send(req: ComposeEmailRequest):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    svc = EmailService()
    res = svc.send_email(
        to=req.to,
        subject=req.subject,
        body=req.body,
        cc=req.cc,
        bcc=req.bcc,
    )
    return {"ok": True, "result": res}


@router.post("/api/email/reply")
async def api_email_reply(req: ReplyEmailRequest):
    _ensure_email_connected()
    from agents.email_agent.tools.email_service import EmailService
    svc = EmailService()
    res = svc.reply(
        message_id=req.message_id,
        thread_id=req.thread_id,
        to=req.to,
        subject=req.subject,
        body=req.body,
        in_reply_to=req.in_reply_to,
    )
    return {"ok": True, "result": res}


# ── Email Contacts ───────────────────────────────────────────────────────────

@router.get("/api/email/contacts")
async def api_email_contacts(q: str = "", limit: int = 200):
    from agents.email_agent.tools.contacts_store import ContactsStore
    store = ContactsStore()
    return {"contacts": store.list(q=q, limit=limit)}


@router.post("/api/email/contacts")
async def api_email_contacts_upsert(req: ContactUpsertRequest):
    from agents.email_agent.tools.contacts_store import ContactsStore
    store = ContactsStore()
    contact = store.upsert(email=req.email, name=req.name or "", notes=req.notes or "")
    return {"contact": contact}


@router.delete("/api/email/contacts/{contact_id}")
async def api_email_contacts_delete(contact_id: str):
    from agents.email_agent.tools.contacts_store import ContactsStore
    store = ContactsStore()
    ok = store.delete(contact_id)
    return {"ok": ok}


# ── Email Knowledge Base ─────────────────────────────────────────────────────

@router.get("/api/email/knowledge")
async def api_email_knowledge(q: str = "", limit: int = 50):
    from agents.email_agent.tools.knowledge_store import KnowledgeStore
    store = KnowledgeStore()
    return {"documents": store.search(query=q, limit=limit)}


@router.post("/api/email/knowledge")
async def api_email_knowledge_add(req: KnowledgeTextRequest):
    from agents.email_agent.tools.knowledge_store import KnowledgeStore
    store = KnowledgeStore()
    doc = store.add_text(title=req.title or "", content=req.content, source=req.source or "")
    return {"document": doc}


@router.post("/api/email/knowledge/upload")
async def api_email_knowledge_upload(file: UploadFile = File(...)):
    from config.settings import UPLOAD_PATH
    from agents.email_agent.tools.knowledge_store import KnowledgeStore

    os.makedirs(UPLOAD_PATH, exist_ok=True)
    dest = os.path.join(UPLOAD_PATH, f"email_kb_{uuid.uuid4().hex}_{file.filename}")
    try:
        with open(dest, "wb") as fh:
            content = await file.read()
            fh.write(content)
        store = KnowledgeStore()
        doc = store.add_file(file_path=dest, title=file.filename)
        return {"document": doc}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/email/knowledge/{doc_id}")
async def api_email_knowledge_delete(doc_id: str):
    from agents.email_agent.tools.knowledge_store import KnowledgeStore
    store = KnowledgeStore()
    ok = store.delete(doc_id)
    return {"ok": ok}


# ── Email Settings ───────────────────────────────────────────────────────────

@router.get("/api/email/settings")
async def api_email_settings_get():
    from agents.email_agent.tools.settings_store import SettingsStore
    store = SettingsStore()
    return {"settings": store.load().__dict__}


@router.post("/api/email/settings")
async def api_email_settings_save(req: EmailSettingsRequest):
    from agents.email_agent.tools.settings_store import SettingsStore
    store = SettingsStore()
    settings = store.save(
        {
            "signature": req.signature or "",
            "default_from_name": req.default_from_name or "",
            "reply_style": req.reply_style or "professional",
            "auto_mark_read": bool(req.auto_mark_read),
            "pinned_labels": list(req.pinned_labels or []),
        }
    )
    return {"settings": settings.__dict__}


# ── Blocked Senders ──

@router.get("/api/email/blocked")
async def api_email_list_blocked():
    _ensure_email_connected()
    from agents.email_agent.agent import db_list_blocked
    return {"blocked": db_list_blocked()}

@router.post("/api/email/block")
async def api_email_block_sender(req: BlockSenderRequest):
    _ensure_email_connected()
    from agents.email_agent.agent import db_block_sender
    db_block_sender(req.email, req.reason or "")
    return {"ok": True, "blocked": req.email}

@router.post("/api/email/unblock")
async def api_email_unblock_sender(req: BlockSenderRequest):
    _ensure_email_connected()
    from agents.email_agent.agent import db_unblock_sender
    db_unblock_sender(req.email)
    return {"ok": True, "unblocked": req.email}


# ── AI Rules ──

@router.get("/api/email/rules")
async def api_email_list_rules():
    _ensure_email_connected()
    from agents.email_agent.agent import db_list_rules
    return {"rules": db_list_rules()}

@router.post("/api/email/rules")
async def api_email_add_rule(req: AIRuleRequest):
    _ensure_email_connected()
    from agents.email_agent.agent import db_add_rule
    rule_id = db_add_rule(req.name, req.instruction, req.action or "label", req.target or "")
    return {"ok": True, "id": rule_id}

@router.delete("/api/email/rules/{rule_id}")
async def api_email_delete_rule(rule_id: str):
    _ensure_email_connected()
    from agents.email_agent.agent import db_delete_rule
    db_delete_rule(rule_id)
    return {"ok": True}


# ── Important Email Count ──

@router.get("/api/email/stats")
async def api_email_stats():
    from pathlib import Path
    try:
        from agents.email_agent.agent import EmailAgent, TOKEN_PATH
    except Exception as e:
        return {"connected": False, "error": str(e)}
    if not Path(TOKEN_PATH).exists():
        return {"connected": False}
    try:
        agent = EmailAgent()
        unread_ids = agent.gmail.search_messages_by_query("is:unread", limit=50)
        important_ids = agent.gmail.search_messages_by_query("is:important is:unread", limit=50)
        return {
            "connected": True,
            "unread_count": len(unread_ids),
            "important_count": len(important_ids),
        }
    except Exception as e:
        return {"connected": True, "unread_count": 0, "important_count": 0, "error": str(e)}
