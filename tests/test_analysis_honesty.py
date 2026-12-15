"""A file analysis that could not read the file must not report success.

The background task is what the file-intelligence UI polls. Before this, any
return from the analyzer was written to the task as Completed 100%, so an
unsupported or unreadable file produced a finished job with nothing in it.

celery is a runtime dependency but is not installed in this offline test
environment, so the module is imported against a minimal stand-in that mirrors
the only parts workers/tasks.py uses: Celery(...), .conf, and
@celery_app.task(bind=True) returning a callable that supplies the task itself.
"""
import sys
import types

import pytest


def _install_celery_stub():
    if "celery" in sys.modules:
        return

    class _Conf:
        def update(self, *args, **kwargs):
            for d in args:
                if isinstance(d, dict):
                    self.__dict__.update(d)
            self.__dict__.update(kwargs)

    class Celery:
        def __init__(self, *args, **kwargs):
            self.conf = _Conf()

        def task(self, *args, **kwargs):
            def decorate(fn):
                def bound(*a, **k):
                    return fn(object(), *a, **k)

                bound.__name__ = getattr(fn, "__name__", "task")
                return bound

            if args and callable(args[0]) and not kwargs:
                return decorate(args[0])
            return decorate

        def autodiscover_tasks(self, *args, **kwargs):
            return None

    celery_mod = types.ModuleType("celery")
    celery_mod.Celery = Celery
    schedules = types.ModuleType("celery.schedules")
    schedules.crontab = lambda *a, **k: None
    celery_mod.schedules = schedules
    sys.modules["celery"] = celery_mod
    sys.modules["celery.schedules"] = schedules


_install_celery_stub()

import services.file.analyzer as analyzer_module  # noqa: E402
import workers.tasks as tasks  # noqa: E402


class _TaskManager:
    def __init__(self):
        self.updates = []

    def update_task(self, task_id, step, progress, is_done=False, result=None):
        self.updates.append(
            {"task_id": task_id, "step": step, "progress": progress, "is_done": is_done, "result": result}
        )

    @property
    def last(self):
        return self.updates[-1]


def _result(error=None):
    return types.SimpleNamespace(
        error=error,
        meta=types.SimpleNamespace(kind="csv"),
        eda=None,
        pdf=None,
        tables=[],
        ui_component="data_menu",
    )


def _run_task(monkeypatch, result):
    manager = _TaskManager()
    monkeypatch.setattr(tasks, "task_manager", manager)
    monkeypatch.setattr("agents.file_agent.core.analyze_file", lambda *a, **k: result)

    out = tasks.analyze_file_task("task-1", "/tmp/synthetic.csv")
    return manager, out


def test_a_readable_file_is_reported_completed(monkeypatch):
    manager, out = _run_task(monkeypatch, _result())

    assert out["status"] == "success"
    assert manager.last["step"] == "Completed"
    assert manager.last["progress"] == 100
    assert manager.last["is_done"] is True


def test_a_failed_analysis_is_reported_as_failed(monkeypatch):
    manager, out = _run_task(monkeypatch, _result("Unsupported file type: .xyz"))

    assert out["status"] == "error"
    assert "Unsupported file type" in out["message"]
    assert manager.last["is_done"] is True
    assert manager.last["progress"] == 0
    assert manager.last["step"].startswith("Failed")
    assert "Completed" not in [u["step"] for u in manager.updates]


def test_a_failed_analysis_is_not_retried(monkeypatch):
    """A file that cannot be read will not improve on a retry."""
    manager, out = _run_task(monkeypatch, _result("File not found: /tmp/gone.csv"))

    assert out["status"] == "error"
    assert len(manager.updates) == 2  # running, then failed


def test_the_file_service_reports_the_same_verdict(monkeypatch):
    monkeypatch.setattr(analyzer_module, "analyze_file", lambda *a, **k: _result("Cannot read this file"))

    out = analyzer_module.FileService(task_manager=None).analyze("/tmp/synthetic.csv")

    assert out["status"] == "error"
    assert out["message"] == "Cannot read this file"


def test_the_file_service_still_reports_success(monkeypatch):
    monkeypatch.setattr(analyzer_module, "analyze_file", lambda *a, **k: _result())

    out = analyzer_module.FileService(task_manager=None).analyze("/tmp/synthetic.csv")

    assert out["status"] == "success"
    assert out["message"] is None
