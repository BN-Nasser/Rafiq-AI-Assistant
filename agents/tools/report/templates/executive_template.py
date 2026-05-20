from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from agents.tools.report.templates.base_template import BaseTemplate, ReportData


class ExecutiveTemplate(BaseTemplate):
    def _shade_cell(self, cell, color_hex: str):
        tc_pr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), color_hex)
        tc_pr.append(shd)

    def _remove_table_borders(self, table):
        tbl = table._tbl
        tbl_pr = tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for border_name in ["top", "left", "bottom", "right", "insideH", "insideV"]:
            border = OxmlElement(f"w:{border_name}")
            border.set(qn("w:val"), "nil")
            borders.append(border)
        tbl_pr.append(borders)

    def _set_para_border_bottom(self, paragraph, color_hex: str, size: str = "8"):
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
        section = doc.sections[0]
        header_table = doc.add_table(rows=1, cols=2)
        header_table.columns[0].width = Inches(4.8)
        header_table.columns[1].width = Inches(1.8)
        self._remove_table_borders(header_table)

        left_cell = header_table.cell(0, 0)
        right_cell = header_table.cell(0, 1)
        self._shade_cell(left_cell, self.colors["primary"])
        self._shade_cell(right_cell, self.colors["primary"])
        left_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        right_cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        p_brand = left_cell.paragraphs[0]
        p_brand.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r_brand = p_brand.add_run("RAFIQ\n")
        r_brand.bold = True
        r_brand.font.size = Pt(28)
        r_brand.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["white"]))
        r_title = p_brand.add_run(data.title)
        r_title.font.size = Pt(14)
        r_title.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["white"]))

        p_date = right_cell.paragraphs[0]
        p_date.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r_date = p_date.add_run(data.date)
        r_date.font.size = Pt(10)
        r_date.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["white"]))

        accent = doc.add_paragraph(" ")
        self._set_para_border_bottom(accent, self.colors["accent"], "18")

        if data.stats:
            h = doc.add_paragraph("Executive Summary")
            h_run = h.runs[0]
            h_run.bold = True
            h_run.font.size = Pt(16)
            h_run.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))

            items = list(data.stats.items())
            rows = (len(items) + 2) // 3
            kpi_table = doc.add_table(rows=rows, cols=3)
            self._remove_table_borders(kpi_table)

            for i, (k, v) in enumerate(items):
                cell = kpi_table.cell(i // 3, i % 3)
                self._shade_cell(cell, self.colors["light"])
                p1 = cell.paragraphs[0]
                p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
                t1 = p1.add_run(str(k))
                t1.font.size = Pt(10)
                t1.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["muted"]))
                p2 = cell.add_paragraph()
                p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
                t2 = p2.add_run(str(v))
                t2.bold = True
                t2.font.size = Pt(22)
                t2.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))

        divider = doc.add_paragraph(" ")
        self._set_para_border_bottom(divider, self.colors["accent"], "10")

        for raw in (data.content or "").splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith("##"):
                p = doc.add_paragraph(line.replace("##", "", 1).strip())
                r = p.runs[0]
                r.bold = True
                r.font.size = Pt(13)
                r.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["secondary"]))
            elif line.startswith("#"):
                p = doc.add_paragraph(line.replace("#", "", 1).strip())
                r = p.runs[0]
                r.bold = True
                r.font.size = Pt(16)
                r.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))
            elif line.startswith("-"):
                p = doc.add_paragraph(line[1:].strip(), style="List Bullet")
                r = p.runs[0]
                r.font.size = Pt(11)
                r.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["text"]))
            else:
                p = doc.add_paragraph(line)
                p.paragraph_format.line_spacing = 1.15
                r = p.runs[0]
                r.font.size = Pt(11)
                r.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["text"]))

        if data.charts:
            chart_heading = doc.add_paragraph("Charts")
            chart_heading.runs[0].bold = True
            chart_heading.runs[0].font.size = Pt(14)
            chart_heading.runs[0].font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["primary"]))
            for chart in data.charts:
                doc.add_picture(chart, width=Inches(6.3))
                c = doc.add_paragraph(f"Figure: {chart.split('/')[-1]}")
                c.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cr = c.runs[0]
                cr.italic = True
                cr.font.size = Pt(9)
                cr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["muted"]))

        footer = section.footer
        f = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
        f.text = "Generated by Rafiq AI Assistant                                Page X"
        fr = f.runs[0]
        fr.font.size = Pt(8)
        fr.font.color.rgb = RGBColor(*self.hex_to_rgb(self.colors["muted"]))
        self._set_para_border_bottom(f, "D9D9D9", "6")