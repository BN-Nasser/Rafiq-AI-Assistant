"""The report tool hands back only files that exist, and says when a chart is missing.

It already refused to return a PDF path for a PDF that was not written. The Word
file had no such check, and a chart that could not be drawn simply vanished from
the report.
"""
import logging
import os

import pytest

from agents.tools.report.report_tool import ReportTool


class _WritingWriter:
    def write(self, data, output_path):
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(b"docx")
        return output_path


class _SilentWriter:
    """Returns as if it wrote, but writes nothing."""

    def write(self, data, output_path):
        return output_path


class _NoPdf:
    def convert(self, word_path, pdf_path, report_data=None):
        return False


class _ChartFails:
    def bar_chart(self, data, title, path):
        raise RuntimeError("matplotlib said: bad data value")


def _tool(tmp_path, writer, chart_tool=None):
    tool = ReportTool.__new__(ReportTool)
    tool.reports_path = str(tmp_path)
    tool.word_writer = writer
    tool.pdf_writer = _NoPdf()
    tool.chart_tool = chart_tool
    return tool


def test_a_writer_that_writes_nothing_does_not_produce_a_path(tmp_path):
    with pytest.raises(RuntimeError):
        _tool(tmp_path, _SilentWriter()).generate("Body text.", template="executive")


def test_a_written_report_comes_back_with_its_path(tmp_path):
    out = _tool(tmp_path, _WritingWriter()).generate("Body text.", template="executive")
    assert os.path.exists(out["word"])
    assert out["pdf"] is None
    assert out["charts_failed"] is False


def test_a_missing_chart_is_reported(tmp_path, caplog):
    body = "Revenue 120, costs 30, margin 90. Body text for the report."
    with caplog.at_level(logging.WARNING):
        out = _tool(tmp_path, _WritingWriter(), _ChartFails()).generate(
            body, template="executive"
        )
    assert out["charts_failed"] is True
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert "bad data value" not in logged
    assert "RuntimeError" in logged
