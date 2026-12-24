
from agents.file_agent.core import analyze_file
from agents.file_agent.tools.eda_engine import run_eda
import logging
import threading

logger = logging.getLogger(__name__)

class FileService:
    def __init__(self, task_manager):
        self.task_manager = task_manager

    def analyze(self, file_path: str, intent_detail: str = "menu"):
        result = analyze_file(file_path, intent_detail)
        # Report what happened: an analysis that could not read the file is an
        # error, not a success with an empty payload.
        return {
            "status": "error" if result.error else "success",
            "message": result.error,
            "ui_component": result.ui_component,
            "meta": result.meta.__dict__ if result.meta else None,
            "eda": result.eda.__dict__ if result.eda else None,
            "pdf": result.pdf.__dict__ if result.pdf else None,
            "error": result.error
        }

    def start_eda_task(self, df, target, features, config):
        task_id = self.task_manager.create_task()
        
        thread = threading.Thread(
            target=self._process_eda_task,
            args=(task_id, df, target, features, config)
        )
        thread.daemon = True
        thread.start()
        return task_id

    def _process_eda_task(self, task_id, df, target, features, config):
        self.task_manager.update_task(task_id, "Calculating Statistics", 40)
        try:
            res = run_eda(df, target=target, features=features, config=config)
            self.task_manager.update_task(task_id, "Completed", 100, is_done=True, result=res)
        except Exception as e:
            logger.error("EDA task failed (%s)", type(e).__name__)
            self.task_manager.update_task(
                task_id, "Failed: the analysis stopped unexpectedly.", 0, is_done=True
            )
