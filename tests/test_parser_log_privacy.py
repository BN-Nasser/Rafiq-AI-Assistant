"""A parser failure must not put the document in the log.

The file parsers logged with logger.exception, which attaches the traceback -
and a parser's exception message can quote the page or cell it was reading.
They also logged the file path, which can carry a person's name. Both now log
the kind of parse and the exception category only.
"""
import logging
import sys

import pytest

from agents.services.task_runner import file_parsers as fp
from agents.services.task_runner import llm_summarizer as ls

SECRET = "PATIENT-NOTE-sentinel"
FILE_NAME = "ahmed-medical-report"


def _records(caplog, name):
    return [r for r in caplog.records if r.name == name]


class FakeDocxModule:
    @staticmethod
    def Document(path):
        raise RuntimeError(SECRET)


class FakeVisionModule:
    @staticmethod
    def init_in_out(args):
        raise RuntimeError(SECRET)

    @staticmethod
    def OCR(*args, **kwargs):
        raise RuntimeError(SECRET)


def test_a_docx_failure_logs_no_exception_text_and_no_path(tmp_path, monkeypatch, caplog):
    path = tmp_path / f"{FILE_NAME}.docx"
    path.write_bytes(b"not really a docx")
    monkeypatch.setitem(sys.modules, "docx", FakeDocxModule())

    with caplog.at_level(logging.DEBUG, logger="agents.services.task_runner.file_parsers"):
        assert fp.extract_text_from_file(str(path)) == ""

    records = _records(caplog, "agents.services.task_runner.file_parsers")
    assert records, "the failure must still be logged"
    record = records[-1]
    assert record.exc_info is None, "no traceback may be attached"
    assert "DOCX" in record.getMessage()
    assert "RuntimeError" in record.getMessage(), "the error category is kept"
    assert SECRET not in record.getMessage()
    assert FILE_NAME not in record.getMessage(), "the file path must not be logged"


def test_a_pdf_failure_logs_no_exception_text_and_no_path(tmp_path, monkeypatch, caplog):
    path = tmp_path / f"{FILE_NAME}.pdf"
    path.write_bytes(b"%PDF-1.4 not really")
    monkeypatch.setitem(sys.modules, "agents.file_agent.tools.libs.deepdoc.vision", FakeVisionModule())

    with caplog.at_level(logging.DEBUG, logger="agents.services.task_runner.file_parsers"):
        assert fp.extract_text_from_file(str(path)) == ""

    records = _records(caplog, "agents.services.task_runner.file_parsers")
    assert records
    record = records[-1]
    assert record.exc_info is None
    assert "RuntimeError" in record.getMessage()
    assert SECRET not in record.getMessage()
    assert FILE_NAME not in record.getMessage()


def test_an_llm_summary_failure_logs_no_exception_text(monkeypatch, caplog):
    def boom(text, system=None, agent_name=None, stream_to_console=None):
        raise RuntimeError(SECRET)

    monkeypatch.setattr(ls, "chat", boom)

    with caplog.at_level(logging.DEBUG, logger="agents.services.task_runner.llm_summarizer"):
        out = ls.summarize_with_llm("a short document")

    records = _records(caplog, "agents.services.task_runner.llm_summarizer")
    assert records
    record = records[-1]
    assert record.exc_info is None
    assert "RuntimeError" in record.getMessage()
    assert SECRET not in record.getMessage()
    # the heuristic fallback is unchanged
    assert out.startswith("a short document")
