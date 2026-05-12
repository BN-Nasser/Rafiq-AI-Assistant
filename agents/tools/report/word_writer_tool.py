import os
from datetime import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from agents.tools.report.templates.base_template import ReportData


class WordWriterTool:
    def write(self, data: ReportData, output_path: str) -> str:
        doc = Document()
        self._set_page_margins(doc)
        self._add_cover_page(doc, data)
        template = self._select_template(data.template)
        template.build(doc, data)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        doc.save(output_path)
        return output_path

    def _set_bottom_line(self, paragraph, color_hex: str, size: str = "12"):
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), size)
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), color_hex)
        p_bdr.append(bottom)
        p_pr.append(p_bdr)

    def _add_cover_page(self, doc, data: ReportData):
        cover_date = data.date or datetime.now().strftime("%Y-%m-%d")
        
        # Dynamic Prepared For based on title or news
        topic_context = data.title.split(" — ")[0] if " — " in data.title else "Professional Intelligence"
        prepared_for = f"{topic_context} Strategist"
        
        classification = "STRATEGIC INTELLIGENCE // INTERNAL USE"
        if any(item.get("importance") == "high" for item in data.news_items):
            classification = "PRIORITY INTELLIGENCE // ACTION REQUIRED"

        top = doc.add_paragraph("RAFIQ AI ECOSYSTEM")
        top.alignment = WD_ALIGN_PARAGRAPH.CENTER
        top_r = top.runs[0]
        top_r.bold = True
        top_r.font.size = Pt(11)
        top_r.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)

        line = doc.add_paragraph(" ")
        self._set_bottom_line(line, "1F3864", "6")

        hero = doc.add_paragraph(data.title)
        hero.alignment = WD_ALIGN_PARAGRAPH.CENTER
        hero_r = hero.runs[0]
        hero_r.bold = True
        hero_r.font.size = Pt(28)
        hero_r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

        subtitle = data.subtitle or "Autonomous Intelligence Briefing"
        sub = doc.add_paragraph(subtitle)
        sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
        sub_r = sub.runs[0]
        sub_r.font.size = Pt(14)
        sub_r.italic = True
        sub_r.font.color.rgb = RGBColor(0x2E, 0x75, 0xB6)

        greeting = doc.add_paragraph("Curated signal analysis for high-stakes decision making.")
        greeting.alignment = WD_ALIGN_PARAGRAPH.CENTER
        g_r = greeting.runs[0]
        g_r.font.size = Pt(10)
        g_r.italic = True
        g_r.font.color.rgb = RGBColor(0x5A, 0x5A, 0x5A)

        info = doc.add_table(rows=4, cols=2)
        
        # Data mapping
        metadata = [
            ("PREPARED FOR", prepared_for),
            ("PREPARED BY", data.author),
            ("REPORT DATE", cover_date),
            ("CLASSIFICATION", classification)
        ]

        for i, (label, value) in enumerate(metadata):
            cells = info.rows[i].cells
            cells[0].text = label
            cells[1].text = value
            
            for cell in cells:
                for p in cell.paragraphs:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for r in p.runs:
                        r.font.size = Pt(9)
                        r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
                        if cell == cells[0]:
                            r.bold = True
                            
        # Space before template content starts (No Page Break here)
        doc.add_paragraph().paragraph_format.space_after = Pt(10)

    def _set_page_margins(self, doc):
        from docx.shared import Cm

        for section in doc.sections:
            section.top_margin = Cm(1.5)
            section.bottom_margin = Cm(1.5)
            section.left_margin = Cm(2)
            section.right_margin = Cm(2)

    def _select_template(self, name: str):
        from agents.tools.report.templates.executive_template import ExecutiveTemplate
        from agents.tools.report.templates.news_template import NewsTemplate
        from agents.tools.report.templates.research_template import ResearchTemplate

        templates = {
            "executive": ExecutiveTemplate(),
            "news": NewsTemplate(),
            "research": ResearchTemplate(),
        }
        return templates.get(name, ExecutiveTemplate())