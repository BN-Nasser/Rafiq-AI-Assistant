import os
import re
import tempfile
import json
import yaml
import time
from datetime import datetime
import shutil
import logging
from agents.services.task_runner.classifier import TaskClassifier
from agents.services.task_runner.tracker import TaskTracker
from agents.services.task_runner.notifier import TaskNotifier
from agents.services.task_runner.file_parsers import (
    extract_text_from_file,
    summarize_text,
)
try:
    from agents.services.task_runner.llm_summarizer import summarize_with_llm
except Exception:
    summarize_with_llm = None

logger = logging.getLogger(__name__)

CODING_KEYWORDS = [
    "python", "pandas", "numpy", "flask", "django", "matplotlib", "pip", ".py",
    "javascript", "js", "node", "npm", "react", "typescript", "ts", ".js", ".ts",
    "bash", "shell", "script", "terminal", "linux", "command", "chmod", "grep", "awk", "sed", ".sh",
    "sql", "query", "database", "select", "insert", "update", "delete", "join", ".sql",
    "rust", "cargo", ".rs", "golang", "go build", ".go"
]

class TaskExecutionEngine:
    def __init__(self, tasks_dir="data/tasks"):
        self.tasks_dir = tasks_dir
        if not os.path.exists(self.tasks_dir):
            os.makedirs(self.tasks_dir)
        self.classifier = TaskClassifier()
        self.tracker = TaskTracker()
        self.notifier = TaskNotifier()
        self._job_id = None

    def parse_md(self, filepath: str) -> dict:
        """Reads a task MD file and returns a structured dict."""
        if not os.path.exists(filepath):
            return {}

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        # Parse Frontmatter
        frontmatter = {}
        fm_match = re.search(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL)
        if fm_match:
            try:
                frontmatter = yaml.safe_load(fm_match.group(1))
            except Exception:
                pass

        # Parse Title
        title_match = re.search(r'^# (.*)$', content, re.MULTILINE)
        title = title_match.group(1) if title_match else ""

        # Parse Tasks
        tasks = []
        # Match main tasks: - [ ] **Title** `[status]`
        # Match subtasks:   - [ ] Title `[status]` (indented)
        lines = content.split('\n')
        current_main_task = None
        
        main_task_pattern = r'^\- \[[ xX]\] \*\*(.*?)\*\* `\[(.*?)\]`(?:\s*<!--\s*attachments:\s*(.*?)\s*-->)?'
        subtask_pattern = r'^\s+\- \[[ xX]\] (.*?) `\[(.*?)\]`(?:\s*<!--\s*attachments:\s*(.*?)\s*-->)?'

        def parse_attachments(blob):
            if not blob:
                return []
            try:
                parsed = json.loads(blob.strip())
                return parsed if isinstance(parsed, list) else []
            except Exception:
                return []

        main_index = 0
        for line in lines:
            main_match = re.match(main_task_pattern, line)
            if main_match:
                main_index += 1
                current_main_task = {
                    "index": str(main_index),
                    "title": main_match.group(1),
                    "status": main_match.group(2),
                    "subtasks": [],
                    "attachments": parse_attachments(main_match.group(3) or "")
                }
                tasks.append(current_main_task)
                continue

            sub_match = re.match(subtask_pattern, line)
            if sub_match and current_main_task:
                sub_index = len(current_main_task["subtasks"]) + 1
                current_main_task["subtasks"].append({
                    "index": f"{current_main_task['index']}.{sub_index}",
                    "title": sub_match.group(1),
                    "status": sub_match.group(2),
                    "attachments": parse_attachments(sub_match.group(3) or "")
                })

        # Parse Log
        log = []
        log_table_match = re.search(r'## (Execution Log|سجل التنفيذ)\s*\n\s*\|.*?\|\s*\n\s*\|.*?\|\s*\n(.*)', content, re.DOTALL)
        if log_table_match:
            log_lines = log_table_match.group(2).strip().split('\n')
            for l in log_lines:
                cells = [c.strip() for c in l.split('|') if c.strip()]
                if len(cells) >= 3 and cells[0] != "—":
                    log.append({
                        "time": cells[0],
                        "task": cells[1],
                        "status": cells[2]
                    })

        return {
            "id": frontmatter.get("id", ""),
            "title": title,
            "status": frontmatter.get("status", "pending"),
            "channel": frontmatter.get("channel", "cli"),
            "tasks": tasks,
            "log": log
        }

    def generate_md(self, title: str, tasks: list, channel: str) -> str:
        """Creates a new MD file from a task structure."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = re.sub(r'[^a-z0-9]', '_', title.lower())[:30].strip('_')
        task_id = f"task_{timestamp}"
        filename = f"{task_id}_{slug}.md"
        filepath = os.path.join(self.tasks_dir, filename)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        content = f"""---
id: {task_id}
title: {title}
created_at: {now_str}
status: pending
approved_at: null
channel: {channel}
---

# {title}

## Tasks

"""
        def attachments_comment(attachments):
            if not attachments:
                return ""
            try:
                return f" <!-- attachments: {json.dumps(attachments, ensure_ascii=False)} -->"
            except Exception:
                return ""

        def render_task_branch(items, depth=0, prefix=""):
            rendered = ""
            for idx, item in enumerate(items, 1):
                if not isinstance(item, dict):
                    continue
                title_text = str(item.get("title", "")).strip() or "Untitled"
                index = f"{prefix}.{idx}" if prefix else str(idx)
                indent = "  " * depth
                # Bold top-level project titles for clarity
                if depth == 0:
                    rendered += f"{indent}- [ ] **{index}. {title_text}** `[pending]`{attachments_comment(item.get('attachments', []))}\n"
                else:
                    rendered += f"{indent}- [ ] {index} {title_text} `[pending]`{attachments_comment(item.get('attachments', []))}\n"
                children = item.get("subtasks", []) or []
                if children:
                    rendered += render_task_branch(children, depth + 1, index)
            return rendered

        # Render each top-level project and separate with horizontal rule for clarity
        for i, t in enumerate(tasks):
            content += render_task_branch([t])
            if i < len(tasks) - 1:
                content += "\n---\n\n"
        # Attachments summary: extract small summaries from attached files so plans can refer to them
        attachments_section = []
        try:
            for task in tasks:
                atts = task.get('attachments', []) or []
                for a in atts:
                    if isinstance(a, dict):
                        stored = a.get('stored_path') or a.get('path') or a.get('storedKey') or a.get('url')
                        filename = a.get('name') or a.get('filename') or os.path.basename(str(stored))
                        summary = ""
                        if stored and os.path.exists(str(stored)):
                            try:
                                text = extract_text_from_file(str(stored), max_chars=30000)
                                # Prefer LLM summarizer when enabled and available
                                use_llm = os.environ.get('ENABLE_LLM_SUMMARIZER', '1') in ('1', 'true', 'True')
                                if use_llm and summarize_with_llm:
                                    summary = summarize_with_llm(text)
                                else:
                                    summary = summarize_text(text, max_length=800)
                            except Exception:
                                summary = "(failed to extract)"
                        else:
                            summary = a.get('note') or a.get('summary') or "(stored externally)"

                        attachments_section.append({
                            'file': filename,
                            'path': stored,
                            'summary': summary
                        })
        except Exception:
            # don't fail MD generation for parser errors
            pass

        if attachments_section:
            content += "## Attachments Summary\n\n"
            for a in attachments_section:
                content += f"- **{a.get('file')}**: {a.get('summary') or '(no summary)'}\n"
            content += "\n"
        content += """## Execution Log

| Time | Task | Status |
|-------|--------|--------|
| — | — | — |
"""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        return os.path.abspath(filepath)

    def create_empty_md(self, title: str, channel: str) -> str:
        """Create a new MD file with frontmatter and Tasks header, returns filepath."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = re.sub(r'[^a-z0-9]', '_', title.lower())[:30].strip('_')
        task_id = f"task_{timestamp}"
        filename = f"{task_id}_{slug}.md"
        filepath = os.path.join(self.tasks_dir, filename)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        content = f"""---
id: {task_id}
title: {title}
created_at: {now_str}
status: pending
approved_at: null
channel: {channel}
---

# {title}

## Tasks

"""
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)
        return os.path.abspath(filepath)

    def append_project_to_md(self, filepath: str, project: dict) -> bool:
        """Append a single project (dict with title/subtasks/attachments) to an existing MD file."""
        if not os.path.exists(filepath):
            return False
        try:
            def attachments_comment_local(attachments):
                if not attachments:
                    return ""
                try:
                    return f" <!-- attachments: {json.dumps(attachments, ensure_ascii=False)} -->"
                except Exception:
                    return ""

            def render_branch_local(item, depth=0, prefix=""):
                rendered = ""
                # normalize item to dict-like shape
                if not isinstance(item, dict):
                    item = {"title": str(item)}
                title_text = str(item.get("title", "")).strip() or "Untitled"
                index = prefix or ""
                indent = "  " * depth
                if depth == 0:
                    rendered += f"{indent}- [ ] **{title_text}** `[pending]`{attachments_comment_local(item.get('attachments', []))}\n"
                else:
                    rendered += f"{indent}- [ ] {title_text} `[pending]`{attachments_comment_local(item.get('attachments', []))}\n"
                children = item.get('subtasks', []) or []
                for child in children:
                    # normalize string children into dicts
                    if not isinstance(child, dict):
                        child = {"title": str(child)}
                    rendered += render_branch_local(child, depth + 1, '')
                return rendered

            rendered = render_branch_local(project)
            if not rendered.endswith("\n"):
                rendered += "\n"

            with open(filepath, 'r', encoding='utf-8') as f:
                lines = f.readlines()

            heading = None
            for i, line in enumerate(lines):
                if line.strip() in self.LOG_HEADINGS:
                    heading = i
                    break

            if heading is None:
                text = "".join(lines).rstrip("\n") + "\n" + rendered
            else:
                before = "".join(lines[:heading])
                if not before.endswith("\n"):
                    before += "\n"
                text = before + rendered + "\n" + "".join(lines[heading:])

            self._write_plan(filepath, text)
            return True
        except Exception:
            return False

    def approve(self, filepath: str) -> bool:
        """Sets status = 'approved' and approved_at = now."""
        if not os.path.exists(filepath):
            return False

        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        new_lines = []
        in_frontmatter = False
        frontmatter_closed = False
        for line in lines:
            if line.strip() == "---" and not frontmatter_closed:
                in_frontmatter = not in_frontmatter
                if not in_frontmatter:
                    frontmatter_closed = True
                new_lines.append(line)
                continue
            
            if in_frontmatter:
                if line.startswith("status:"):
                    new_lines.append("status: approved\n")
                elif line.startswith("approved_at:"):
                    new_lines.append(f"approved_at: {now_str}\n")
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)

        self._write_plan(filepath, "".join(new_lines))

        return True

    async def execute(self,
                      filepath: str,
                      on_step_done: callable = None,
                      job_id: str = None) -> dict:
        """
        Executes all tasks in the MD file in order.
        Classifies each task and routes to correct agent.
        """
        self._job_id = job_id or "task_runner"
        plan = self.parse_md(filepath)
        results = {
            "total": 0,
            "done": 0,
            "failed": 0,
            "skipped": 0,
            "filepath": filepath
        }

        all_steps = []
        def collect_steps(items):
            for task in items:
                all_steps.append(task)
                for sub in task.get("subtasks", []):
                    if isinstance(sub, dict):
                        collect_steps([sub])

        collect_steps(plan.get("tasks", []))

        results["total"] = len(all_steps)

        for step in all_steps:
            if step.get("status") == "done":
                results["done"] += 1
                continue

            start_time = time.time()
            index = step.get("index", "1")
            title = step.get("title", "")

            # Mark as running
            self.update_step_status(
                filepath, index, "running"
            )

            if on_step_done:
                try:
                    on_step_done({
                        "index": index,
                        "title": title,
                        "status": "running"
                    })
                except Exception:
                    pass

            # Classify and execute
            task_type = self.classifier.classify(step)
            step["task_type"] = task_type

            skipped = False
            try:
                if self.is_code_task(title):
                    result = await self._execute_code_task(
                        step
                    )
                else:
                    # Rafiq only runs code steps. Anything else is the user's to do:
                    # never report a step as done when nothing was done.
                    result = {
                        "success": False,
                        "skipped": True,
                        "error": "needs you: Rafiq does not run this step automatically",
                    }

                success = result.get("success", False)
                skipped = result.get("skipped", False)
                error = result.get("error")
                final_status = (
                    "skipped" if skipped else ("done" if success else "failed")
                )

            except Exception as e:
                success = False
                skipped = False
                error = str(e)
                final_status = "failed"
                # The step title is the user's own text and the provider
                # error can quote what it was reading, so neither goes to
                # the log: the step number and the error type identify it.
                logger.error(
                    "Step %s failed (error category: %s)",
                    index,
                    type(e).__name__,
                )

            elapsed = time.time() - start_time

            # Update MD file
            self.update_step_status(
                filepath, index, final_status
            )
            self._append_log(filepath, title, final_status, error if error else "")

            # Track stats
            tracked = self.tracker.record_step(
                task_id=f"{filepath}_{index}",
                task_title=title,
                task_type=task_type,
                status=final_status,
                elapsed=elapsed,
                error=error if not success else None
            )
            if not tracked:
                logger.warning(
                    "Step %s ran as '%s', but its stats entry could not be saved",
                    index,
                    final_status,
                )

            # Notify sources
            await self.notifier.notify_all(
                step, final_status
            )

            # Update counts
            if skipped:
                results["skipped"] += 1
            elif success:
                results["done"] += 1
            else:
                results["failed"] += 1

            if on_step_done:
                try:
                    on_step_done({
                        "index": index,
                        "title": title,
                        "status": final_status,
                        "elapsed": round(elapsed, 1),
                        "error": error
                    })
                except Exception:
                    pass

        return results

    # The plan file ends with an Execution Log table. Both "append" paths used
    # to write at the end of the file, which put a new project inside that table
    # and later log rows below the project list.
    LOG_HEADINGS = ("## Execution Log", "## سجل التنفيذ")

    @staticmethod
    def _write_plan(filepath: str, text: str) -> None:
        """Write a plan file atomically: unique temp file, fsync, os.replace."""
        directory = os.path.dirname(os.path.abspath(filepath))
        tmp = ""
        try:
            fd, tmp = tempfile.mkstemp(
                dir=directory,
                prefix=f".{os.path.basename(filepath)}.",
                suffix=".tmp",
            )
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, filepath)
            tmp = ""
        except OSError:
            if tmp and os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            raise

    def _log_table_rows(self, lines):
        """(first row, line after last row) of the log table, or None."""
        heading = None
        for i, line in enumerate(lines):
            if line.strip() in self.LOG_HEADINGS:
                heading = i
                break
        if heading is None:
            return None

        i = heading + 1
        while i < len(lines) and not lines[i].strip().startswith("|"):
            if lines[i].lstrip().startswith("#"):
                return None
            i += 1
        if i >= len(lines):
            return None

        end = i
        while end < len(lines) and lines[end].strip().startswith("|"):
            end += 1
        return i, end

    # A step line is: indentation, checkbox, title (bold on a main task),
    # the status tag, and then anything the plan put after that tag - the
    # attachments comment generate_md writes, or a trailing note. Only the
    # checkbox and the status tag are ours to rewrite; the rest of the line
    # belongs to the user's plan and has to survive a status change.
    _MAIN_STEP_RE = re.compile(
        r'^(?P<lead>- \[[ xX])(?P<mid>\] \*\*.*?\*\* `\[)(?P<status>.*?)(?P<tail>\]`.*)$'
    )
    _SUB_STEP_RE = re.compile(
        r'^(?P<lead>\s+- \[[ xX])(?P<mid>\] .*? `\[)(?P<status>.*?)(?P<tail>\]`.*)$'
    )

    @staticmethod
    def _rewrite_step_line(match, status: str) -> str:
        """Same line, new checkbox and status tag, everything else kept."""
        checked = "x" if status == "done" else " "
        lead = match.group("lead")
        return lead[:-1] + checked + match.group("mid") + status + match.group("tail")

    def update_step_status(self, filepath, index, status):
        """Updates a specific task/subtask status in the MD file.

        Rewrites only the checkbox and the status tag. The attachments
        comment and any trailing text on that line are kept: executing a plan
        must not delete the files the plan was built on.
        """
        if not os.path.exists(filepath):
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        new_lines = []

        # Indices are not in the file, so they are counted while reading:
        # a main task is "1", the lines indented under it are "1.1", "1.2", ...
        main_index = 0
        sub_index = 0

        for line in lines:
            body = line.rstrip("\n")
            ending = line[len(body):]

            main_match = self._MAIN_STEP_RE.match(body)
            if main_match:
                main_index += 1
                sub_index = 0  # reset sub index
                if str(main_index) == str(index):
                    new_lines.append(self._rewrite_step_line(main_match, status) + ending)
                    continue

            sub_match = self._SUB_STEP_RE.match(body)
            if sub_match:
                sub_index += 1
                full_index = f"{main_index}.{sub_index}"
                if str(full_index) == str(index):
                    new_lines.append(self._rewrite_step_line(sub_match, status) + ending)
                    continue

            new_lines.append(line)

        self._write_plan(filepath, "".join(new_lines))

        # Sync to Notion if connected
        self._sync_to_notion(filepath, index, status)

    def _sync_to_notion(self, filepath, index, status):
        """Notion status sync is not built yet.

        This used to log "Syncing task ... to Notion..." and then do nothing,
        which reads like the status was pushed. Nothing is sent, so it says so
        instead of reporting a sync that never happened.
        """
        try:
            from utils.capabilities import is_capable
            connected = bool(is_capable("notion"))
        except Exception as e:
            logger.debug(f"Notion capability check failed: {e}")
            return

        if connected:
            logger.warning(
                f"Notion is connected, but status sync is not implemented: "
                f"task {index} status '{status}' was not sent to Notion"
            )

    def is_code_task(self, task_title: str) -> bool:
        title_lower = task_title.lower()
        return any(kw in title_lower for kw in CODING_KEYWORDS)

    def _update_global_status(self, filepath, status):
        with open(filepath, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        
        new_lines = []
        in_fm = False
        fm_closed = False
        for line in lines:
            if line.strip() == "---" and not fm_closed:
                in_fm = not in_fm
                if not in_fm:
                    fm_closed = True
                new_lines.append(line)
                continue
            if in_fm and line.startswith("status:"):
                new_lines.append(f"status: {status}\n")
            else:
                new_lines.append(line)

        self._write_plan(filepath, "".join(new_lines))

    def _append_log(self, filepath, task_title, status, error=""):
        now_str = datetime.now().strftime("%H:%M:%S")
        status_icon = {
            "pending": "Pending",
            "running": "Running...",
            "done": "Done ✅",
            "failed": "Failed ❌",
            "skipped": "Skipped"
        }.get(status, status)

        if error:
            status_icon += f" ({error[:30]}...)"

        log_entry = f"| {now_str} | {task_title} | {status_icon} |"

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        rows = self._log_table_rows(content.splitlines(keepends=True))
        if rows is None:
            # No table to write into: add one rather than a stray row at the end.
            text = (
                content.rstrip("\n")
                + "\n\n## Execution Log\n\n"
                + "| Time | Task | Status |\n|-------|--------|--------|\n"
                + log_entry + "\n"
            )
        else:
            lines = content.splitlines(keepends=True)
            first, end = rows
            placeholder = None
            for i in range(first, end):
                if lines[i].strip().replace(" ", "") == "|—|—|—|":
                    placeholder = i
                    break
            if placeholder is not None:
                lines[placeholder] = log_entry + "\n"
            else:
                lines.insert(end, log_entry + "\n")
            text = "".join(lines)

        self._write_plan(filepath, text)

    async def _execute_code_task(self,
                                  step: dict) -> dict:
        """Routes coding tasks to CodeAgent."""
        try:
            from agents.code_agent.agent import CodeAgent
            from graph.state import GraphState

            state = GraphState(
                user_input=step.get("title", ""),
                intent="code_execution",
                channel="task_runner"
            )
            agent = CodeAgent()
            result = await agent.run(state)

            return {
                "success": result.get(
                    "code_execution_result", {}
                ).get("status") == "success",
                "output": result.get("chat_reply", ""),
                "error": result.get(
                    "code_execution_result", {}
                ).get("error")
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e)
            }

    def get_stats(self) -> dict:
        """Returns today's execution stats."""
        return self.tracker.get_today_stats()
