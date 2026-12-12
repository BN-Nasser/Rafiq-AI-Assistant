import os

from agents.tools.report.report_tool import ReportTool


class _Writer:
    def __init__(self, tmp_path):
        self.tmp = tmp_path

    def write(self, data, output_path):
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(b"docx")
        return output_path


class _PdfOk:
    def convert(self, word_path, pdf_path, report_data=None):
        with open(pdf_path, "wb") as f:
            f.write(b"%PDF")
        return True


class _PdfFail:
    def convert(self, word_path, pdf_path, report_data=None):
        return False


def _tool(tmp_path, pdf_writer):
    tool = ReportTool.__new__(ReportTool)
    tool.reports_path = str(tmp_path)
    tool.word_writer = _Writer(tmp_path)
    tool.pdf_writer = pdf_writer
    return tool


def test_missing_pdf_is_not_reported_as_a_path(tmp_path):
    out = _tool(tmp_path, _PdfFail()).generate("Some plain text report body.", template="executive")
    assert out["word"] and os.path.exists(out["word"])
    assert out["pdf"] is None


def test_real_pdf_path_is_returned(tmp_path):
    out = _tool(tmp_path, _PdfOk()).generate("Some plain text report body.", template="executive")
    assert out["pdf"] and os.path.exists(out["pdf"])
