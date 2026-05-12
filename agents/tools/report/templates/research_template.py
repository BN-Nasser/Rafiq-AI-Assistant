from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from agents.tools.report.templates.base_template import BaseTemplate, ReportData


class ResearchTemplate(BaseTemplate):
    def _set_left_border(self, paragraph, color_hex: str, size: str = "14"):
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        left = OxmlElement("w:left")
        left.set(qn("w:val"), "single")
        left.set(qn("w:sz"), size)
        left.set(qn("w:space"), "6")
        left.set(qn("w:color"), color_hex)
        p_bdr.append(left)
        p_pr.append(p_bdr)

    def _set_bottom_line(self, paragraph, color_hex: str, size: str = "10"):
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), size)
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), color_hex)
        p_bdr.append(bottom)
        p_pr.append(p_bdr)

    def build(self, doc, data: ReportData) -> None:
        toc_title = doc.add_paragraph("Table of Contents")
        toc_title.runs[0].bold = True
        toc_title.runs[0].font.size = Pt(16)
        toc_title.runs[0].font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))

        current_page = 3
        for s in data.sections:
            heading = s.get("heading", "Section")
            level = int(s.get("level", 1))
            dots = "." * max(4, 60 - len(heading))
            p = doc.add_paragraph(f"{'  ' * (level - 1)}{heading} {dots} {current_page}")
            p.runs[0].font.size = Pt(11)
            p.runs[0].font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["text"]))
            current_page += 1
        doc.add_page_break()

        for s in data.sections:
            heading = s.get("heading", "Section")
            level = int(s.get("level", 1))
            content = s.get("content", "")
            hp = doc.add_paragraph(heading)
            if level == 1:
                self._set_left_border(hp, self.colors["primary"])
                hr = hp.runs[0]
                hr.bold = True
                hr.font.size = Pt(16)
                hr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))
            else:
                hr = hp.runs[0]
                hr.bold = True
                hr.font.size = Pt(13)
                hr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["secondary"]))

            cp = doc.add_paragraph(content)
            cp.paragraph_format.line_spacing = 1.15
            cp.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            cr = cp.runs[0]
            cr.font.size = Pt(11)
            cr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["text"]))

        findings_title = doc.add_paragraph("Key Findings")
        findings_title.runs[0].bold = True
        findings_title.runs[0].font.size = Pt(13)
        findings_title.runs[0].font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))

        findings = []
        for s in data.sections[:5]:
            snippet = s.get("content", "").strip()
            if snippet:
                findings.append(snippet.split(".")[0].strip())
        for item in findings:
            bp = doc.add_paragraph(item, style="List Bullet")
            bp.runs[0].font.size = Pt(10)

        refs = doc.add_paragraph("References")
        refs.runs[0].bold = True
        refs.runs[0].font.size = Pt(13)
        refs.runs[0].font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))
        for i, s in enumerate(data.sections[:8], start=1):
            rp = doc.add_paragraph(f"{i}. {s.get('heading', 'Source')}")
            rr = rp.runs[0]
            rr.font.size = Pt(10)
            rr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["text"]))