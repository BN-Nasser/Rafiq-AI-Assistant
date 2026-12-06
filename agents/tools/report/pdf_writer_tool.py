import os
import re
import subprocess


class PDFWriterTool:
    def convert(self, word_path: str, pdf_path: str, report_data: dict | None = None) -> str:
        try:
            from docx2pdf import convert

            convert(word_path, pdf_path)
            self._inject_links_from_report_data(pdf_path, report_data)
            return pdf_path
        except Exception:
            if self._convert_with_soffice(word_path, pdf_path):
                self._inject_links_from_report_data(pdf_path, report_data)
                return pdf_path
            self._fallback_reportlab(word_path, pdf_path, report_data=report_data)
            self._inject_links_from_report_data(pdf_path, report_data)
            return pdf_path

    def _convert_with_soffice(self, word_path: str, pdf_path: str) -> bool:
        soffice = self._find_soffice()
        if not soffice:
            return False
        out_dir = os.path.dirname(pdf_path) or "."
        base_name = os.path.splitext(os.path.basename(word_path))[0] + ".pdf"
        generated = os.path.join(out_dir, base_name)
        try:
            subprocess.run(
                [
                    soffice,
                    "--headless",
                    "--convert-to",
                    "pdf:writer_pdf_Export",
                    "--outdir",
                    out_dir,
                    word_path,
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=120,
            )
            if os.path.exists(generated):
                if generated != pdf_path:
                    os.replace(generated, pdf_path)
                return True
            return False
        except Exception:
            return False

    def _find_soffice(self) -> str:
        for cmd in ["soffice", "libreoffice"]:
            path = self._which(cmd)
            if path:
                return path
        return ""

    def _which(self, cmd: str) -> str:
        from shutil import which

        p = which(cmd)
        return p or ""

    def _fallback_reportlab(self, word_path: str, pdf_path: str, report_data: dict | None = None):
        from docx import Document
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        doc_in = Document(word_path)
        doc_out = SimpleDocTemplate(pdf_path, pagesize=A4)
        styles = getSampleStyleSheet()
        link_style = ParagraphStyle(
            name="LinkStyle",
            parent=styles["Normal"],
            fontSize=9,
            textColor=colors.HexColor("#2E75B6"),
            underline=True,
        )
        story = []

        for para in doc_in.paragraphs:
            text = (para.text or "").strip()
            if text:
                story.append(Paragraph(self._escape_xml(text), styles["Normal"]))

            for url in self._extract_urls_from_paragraph(para):
                short = (url[:60] + "...") if len(url) > 60 else url
                link_text = f'<link href="{self._escape_attr(url)}"><u>Open article: {self._escape_xml(short)}</u></link>'
                story.append(Paragraph(link_text, link_style))

            if text:
                story.append(Spacer(1, 6))
        doc_out.build(story)

    def _extract_urls_from_paragraph(self, para) -> list[str]:
        urls = []
        try:
            rels = para.part.rels
            for hyperlink in para._p.xpath('.//w:hyperlink'):
                rid = hyperlink.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
                if rid and rid in rels:
                    target = str(rels[rid].target_ref)
                    if target.startswith("http"):
                        urls.append(target)
        except Exception:
            pass

        if not urls:
            text = para.text or ""
            urls.extend(re.findall(r"https?://\S+", text))

        dedup = []
        seen = set()
        for url in urls:
            cleaned = url.strip().rstrip(').,;')
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                dedup.append(cleaned)
        return dedup

    def _escape_xml(self, text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    def _escape_attr(self, text: str) -> str:
        return self._escape_xml(text).replace('"', "&quot;")

    def _inject_links_from_report_data(self, pdf_path: str, report_data: dict | None = None) -> None:
        if not isinstance(report_data, dict):
            return
        news_items = report_data.get("news_items", [])
        if not isinstance(news_items, list) or not news_items:
            return
        try:
            import fitz
        except Exception:
            return

        try:
            doc = fitz.open(pdf_path)
            for item in news_items:
                source = (item.get("source", "") or "").strip()
                url = (item.get("url", "") or "").strip()
                if not source or not url:
                    continue

                label = f"Open full article on {source}"
                for page in doc:
                    rects = page.search_for(label)
                    for rect in rects:
                        page.insert_link({"kind": fitz.LINK_URI, "from": rect, "uri": url})

            doc.saveIncr()
            doc.close()
        except Exception:
            return
