import logging
import os
import uuid
import json
from fastapi import Request, Form, UploadFile, File, BackgroundTasks
from fastapi.responses import JSONResponse
from config.task_payload import normalize_task_payload
from config.task_rewriter import apply_targeted_rewrite
from agents.services.task_runner.engine import TaskExecutionEngine
from config.routes.runtime import jobs

# Shown when a plan run raises. The exception text can quote a step's prompt or
# a provider's error body, so the page gets this sentence and the log gets the
# error type.
RUN_FAILED_MESSAGE = "The task run stopped with an error. The details are in the server log."

logger = logging.getLogger("Rafiq.Server")

from fastapi import APIRouter

router = APIRouter()

@router.post("/api/tasks/generate")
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


@router.post("/api/tasks/preview")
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


@router.post("/api/tasks/commit")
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

@router.get("/api/tasks/list")
async def list_task_plans():
    """Every plan the user has, even when one of them cannot be read.

    One unreadable file used to raise and take the whole list with it, so a
    single bad file hid every plan. Such a file is now counted and skipped.
    """
    engine = TaskExecutionEngine()
    try:
        files = [f for f in os.listdir(engine.tasks_dir) if f.endswith('.md')]
    except OSError as e:
        logger.error("task plans could not be listed (error category: %s)", type(e).__name__)
        return {"plans": [], "unreadable": 0}

    plans = []
    unreadable = 0
    for f in sorted(files, reverse=True):
        try:
            data = engine.parse_md(os.path.join(engine.tasks_dir, f))
        except Exception as e:
            logger.error("a task plan could not be read (error category: %s)", type(e).__name__)
            unreadable += 1
            continue
        if not data:
            unreadable += 1
            continue
        plans.append(data)

    return {"plans": plans, "unreadable": unreadable}

@router.post("/api/tasks/update")
async def update_task_plan(request: Request):
    """Rewrite a plan's task list as unrun, unapproved work.

    A saved edit is new work: the plan goes back to pending, the approval
    timestamp is cleared and every step goes back to pending. Nothing about
    which steps used to be done is carried over - not by title and not by
    position - because a saved edit may point an old title at different work.
    What the file keeps is its history: the id, created_at and channel, the
    execution log rows, and each step's attachments.
    """
    data = await request.json()
    filepath = data.get("filepath")
    tasks = data.get("tasks", [])

    if not filepath or not os.path.exists(filepath):
        return JSONResponse(status_code=404, content={"error": "Plan file not found"})

    engine = TaskExecutionEngine()
    existing = engine.parse_md(filepath)

    with open(filepath, "r", encoding="utf-8") as f:
        raw = f.read()

    # Creation metadata is kept; execution state and approval are reset.
    frontmatter_lines = []
    if raw.startswith("---"):
        close = raw.find("\n---", 3)
        if close != -1:
            frontmatter_lines = raw[3:close].strip("\n").splitlines()

    kept = []
    saw_status = False
    saw_approved = False
    for line in frontmatter_lines:
        if line.startswith("status:"):
            kept.append("status: pending")
            saw_status = True
        elif line.startswith("approved_at:"):
            kept.append("approved_at: null")
            saw_approved = True
        else:
            kept.append(line)

    if not kept:
        from datetime import datetime as dt_mod
        kept = [
            f"id: {existing.get('id', '')}",
            f"title: {existing.get('title', '')}",
            f"created_at: {dt_mod.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "status: pending",
            "approved_at: null",
            f"channel: {existing.get('channel', 'web')}",
        ]
    else:
        if not saw_status:
            kept.append("status: pending")
        if not saw_approved:
            kept.append("approved_at: null")

    # The headings the file already uses, so an Arabic plan stays Arabic.
    tasks_heading = "## المهام" if "## المهام" in raw else "## Tasks"
    log_heading = "## سجل التنفيذ" if "## سجل التنفيذ" in raw else "## Execution Log"

    def attachments_comment(attachments):
        if not attachments:
            return ""
        try:
            return f" <!-- attachments: {json.dumps(attachments, ensure_ascii=False)} -->"
        except Exception:
            return ""

    body = ""
    for task in tasks:
        main_title = task.get("title", "Untitled")
        body += f"- [ ] **{main_title}** `[pending]`{attachments_comment(task.get('attachments', []))}\n"
        for sub in task.get("subtasks", []):
            if isinstance(sub, dict):
                sub_title = sub.get("title", "")
                sub_attachments = sub.get("attachments", [])
            else:
                sub_title = sub
                sub_attachments = []
            body += f"  - [ ] {sub_title} `[pending]`{attachments_comment(sub_attachments)}\n"
        body += "\n"

    # The log table as it stands, header and rows: a run's history is kept.
    lines = raw.splitlines()
    log_section = ""
    for i, line in enumerate(lines):
        if line.strip() == log_heading:
            log_section = "\n".join(lines[i:]).rstrip("\n") + "\n"
            break
    if not log_section:
        log_section = (
            f"{log_heading}\n\n"
            "| Time | Task | Status |\n|-------|--------|--------|\n| — | — | — |\n"
        )

    title = existing.get("title", "")
    content = (
        f"---\n" + "\n".join(kept) + f"\n---\n\n"
        f"# {title}\n\n"
        f"{tasks_heading}\n\n"
        f"{body}\n"
        f"{log_section}"
    )

    engine._write_plan(filepath, content)

    return {"status": "success", "tasks": tasks}


def plan_result_reply(result: dict, progress_log: list | None = None) -> str:
    """Summary of a plan run that says what really happened.

    A run is only "complete" when every step actually ran and succeeded;
    skipped steps (Rafiq does not run them) are called out by name.
    """
    total = int(result.get("total") or 0)
    done = int(result.get("done") or 0)
    failed = int(result.get("failed") or 0)
    skipped = int(result.get("skipped") or 0)

    if failed == 0 and skipped == 0:
        head = "✅ **Task Plan Complete**"
    else:
        head = "⚠️ **Task Plan Finished - not everything was done**"

    lines = [
        head,
        "",
        f"Done: {done}/{total}",
        f"Failed: {failed}/{total}",
    ]
    if skipped:
        lines.append(f"Needs you (Rafiq does not run these): {skipped}/{total}")
    if progress_log:
        lines += ["", "**Log:**", *progress_log]
    return "\n".join(lines)


@router.post("/api/tasks/approve")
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
            icons = {"running": "⏳", "done": "✅", "skipped": "⏭️", "failed": "❌"}
            icon = icons.get(status, "❌")
            msg = f"{icon} {title} ({status})"
            progress_log.append(msg)
            jobs[jid]["events"].append({
                "event": "progress",
                "data": json.dumps({"step": title, "status": status, "current_action": msg})
            })
        
        try:
            result = await engine.execute(filepath, on_step_done)
        except Exception as e:
            # A run that raises used to leave the job on "running" for ever, so
            # the UI polled a job that would never finish and showed nothing.
            # The exception text can quote the step's own prompt or a
            # provider's error body, and the reply, the state and the event all
            # reach the page, so only the error type goes to the log.
            logger.error(
                "task plan run failed (error category: %s)", type(e).__name__
            )
            jobs[jid]["status"] = "failed"
            jobs[jid]["reply"] = (
                "⚠️ **Task Plan Stopped**\n\n"
                f"The run stopped with an error after {len(progress_log)} step(s).\n\n"
                "The plan file shows what ran before the error. "
                "The details are in the server log."
            )
            jobs[jid]["state"] = {
                "intent": "task_execution",
                "filepath": filepath,
                "error": RUN_FAILED_MESSAGE,
            }
            jobs[jid]["events"].append({
                "event": "error",
                "data": json.dumps({"error": RUN_FAILED_MESSAGE}),
            })
            return

        reply = plan_result_reply(result, progress_log)

        jobs[jid]["status"] = "completed"
        jobs[jid]["reply"] = reply
        jobs[jid]["state"] = {"intent": "task_execution", "filepath": filepath}
    
    background_tasks.add_task(run_task_execution, job_id)
    return {"job_id": job_id, "status": "started"}


@router.post("/api/tasks/upload")
async def upload_task_attachment(
    file: UploadFile = File(...),
    project_id: str = Form("default"),
    task_id: str = Form(None),
):
    """Upload a file and store it under data/uploads/<project_id>/<task_id>/
    Returns JSON with `stored_path` and a public url under `/data/uploads`.
    """
    try:
        # Security: enforce allowed extensions and max size, stream to disk
        # (never buffer the whole upload in memory).
        from utils.uploads import (
            DOC_EXTS, UploadTooLarge, UploadTypeNotAllowed,
            sanitize_filename, validate_extension, save_upload_stream,
        )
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

        safe_name = sanitize_filename(file.filename or "upload")
        dest_path = target_dir / safe_name

        try:
            validate_extension(safe_name, DOC_EXTS)
        except UploadTypeNotAllowed as e:
            return JSONResponse(status_code=400, content={"error": str(e)})

        try:
            await save_upload_stream(file, dest_path, MAX_BYTES)
        except UploadTooLarge as e:
            return JSONResponse(status_code=413, content={"error": str(e)})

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
