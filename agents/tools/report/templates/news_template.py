from datetime import datetime
import imghdr
import re
import tempfile
from typing import Dict, List
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageStat
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt, RGBColor

from agents.tools.report.templates.base_template import BaseTemplate, RAFIQ_COLORS, ReportData


class NewsTemplate(BaseTemplate):
    def build(self, doc: Document, data: ReportData) -> None:
        self._set_document_style(doc)
        # 1. Topic Index on Cover Page
        self._build_topic_index(doc, data)
        
        # 2. Start News Section on Page 2 with Header and Stats
        doc.add_page_break()
        self._build_header(doc, data)
        self._build_stats_bar(doc, data)
        
        # 3. Render Items
        self._build_news_items(doc, data)
        self._build_trending_topics(doc, data)
        self._build_footer(doc, data)

    def _set_document_style(self, doc):
        style = doc.styles["Normal"]
        style.font.name = "Segoe UI"
        style.font.size = Pt(11)

    def _build_header(self, doc, data):
        table = doc.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.style = "Table Grid"

        for cell in table.rows[0].cells:
            tc = cell._tc
            tc_pr = tc.get_or_add_tcPr()
            tc_borders = OxmlElement("w:tcBorders")
            for side in ["top", "left", "bottom", "right"]:
                border = OxmlElement(f"w:{side}")
                border.set(qn("w:val"), "nil")
                tc_borders.append(border)
            tc_pr.append(tc_borders)

        left = table.rows[0].cells[0]
        self._set_cell_background(left, RAFIQ_COLORS["dark"])
        left.width = Inches(4.5)
        title_p = left.paragraphs[0]
        title_p.paragraph_format.space_before = Pt(8)
        title_p.paragraph_format.space_after = Pt(2)

        run1 = title_p.add_run("RAFIQ  ")
        run1.bold = True
        run1.font.size = Pt(22)
        run1.font.color.rgb = RGBColor(0x00, 0xB0, 0xF0)

        run2 = title_p.add_run("INTELLIGENCE")
        run2.bold = True
        run2.font.size = Pt(22)
        run2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        subtitle_p = left.add_paragraph()
        subtitle_p.paragraph_format.space_before = Pt(2)
        subtitle_p.paragraph_format.space_after = Pt(8)
        sub_run = subtitle_p.add_run(f"Daily News Brief  •  {data.subtitle}")
        sub_run.font.size = Pt(9)
        sub_run.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)
        sub_run.italic = True

        right = table.rows[0].cells[1]
        self._set_cell_background(right, RAFIQ_COLORS["dark"])
        right.width = Inches(2)
        date_p = right.paragraphs[0]
        date_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        date_p.paragraph_format.space_before = Pt(12)

        now = datetime.now(ZoneInfo("Africa/Cairo"))
        date_run = date_p.add_run(now.strftime("%B %d, %Y"))
        date_run.bold = True
        date_run.font.size = Pt(11)
        date_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        day_p = right.add_paragraph()
        day_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        day_run = day_p.add_run(now.strftime("%A"))
        day_run.font.size = Pt(9)
        day_run.font.color.rgb = RGBColor(0x00, 0xB0, 0xF0)

        accent = doc.add_paragraph()
        accent.paragraph_format.space_before = Pt(0)
        accent.paragraph_format.space_after = Pt(0)
        p_pr = accent._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "12")
        bottom.set(qn("w:color"), RAFIQ_COLORS["accent"])
        p_bdr.append(bottom)
        p_pr.append(p_bdr)

    def _build_stats_bar(self, doc, data):
        if not data.news_items:
            return

        high = sum(1 for n in data.news_items if n.get("importance") == "high")
        medium = sum(1 for n in data.news_items if n.get("importance") == "medium")
        low = sum(1 for n in data.news_items if n.get("importance") == "low")
        total = len(data.news_items)

        doc.add_paragraph().paragraph_format.space_before = Pt(8)

        table = doc.add_table(rows=1, cols=4)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER

        stats = [
            (str(total), "Total Stories", RAFIQ_COLORS["secondary"]),
            (str(high), "High Priority", RAFIQ_COLORS["danger"]),
            (str(medium), "Medium", RAFIQ_COLORS["warning"]),
            (str(low), "General", RAFIQ_COLORS["muted"]),
        ]

        for i, (value, label, color) in enumerate(stats):
            cell = table.rows[0].cells[i]
            self._set_cell_background(cell, color)
            self._remove_cell_borders(cell)

            num_p = cell.paragraphs[0]
            num_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            num_p.paragraph_format.space_before = Pt(6)
            num_run = num_p.add_run(value)
            num_run.bold = True
            num_run.font.size = Pt(20)
            num_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

            lbl_p = cell.add_paragraph()
            lbl_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            lbl_p.paragraph_format.space_after = Pt(6)
            lbl_run = lbl_p.add_run(label)
            lbl_run.font.size = Pt(8)
            lbl_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    def _build_topic_index(self, doc, data):
        if not data.news_items:
            return
            
        topics = {}
        for item in data.news_items:
            t = item.get("topic_tag", "General")
            topics[t] = topics.get(t, 0) + 1
            
        doc.add_paragraph().paragraph_format.space_before = Pt(20)
        title_p = doc.add_paragraph()
        title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = title_p.add_run("INTELLIGENCE INDEX & COVERAGE")
        r.bold = True
        r.font.size = Pt(11)
        r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
        
        # Create a professional looking table
        table = doc.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.width = Inches(5.0)
        
        # Header Row
        hdr_cells = table.rows[0].cells
        self._set_cell_background(hdr_cells[0], "1F3864")
        self._set_cell_background(hdr_cells[1], "1F3864")
        
        h1 = hdr_cells[0].paragraphs[0].add_run("Strategic Topic")
        h1.bold = True
        h1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        h1.font.size = Pt(10)
        
        h2 = hdr_cells[1].paragraphs[0].add_run("Analyzed Stories")
        h2.bold = True
        h2.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        h2.font.size = Pt(10)
        hdr_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

        for name, count in topics.items():
            row_cells = table.add_row().cells
            row_cells[0].text = name
            row_cells[1].text = str(count)
            row_cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            
            # Subtle styling for rows
            for cell in row_cells:
                for p in cell.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(10)
                        run.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)
        
        # REMOVED page break from here to keep it on cover page
        doc.add_paragraph().paragraph_format.space_after = Pt(10)

    def _build_news_items(self, doc, data):
        if not data.news_items:
            return
            
        # Group by topic
        grouped = {}
        for item in data.news_items:
            tag = item.get("topic_tag", "General")
            if tag not in grouped:
                grouped[tag] = []
            grouped[tag].append(item)

        importance_config = {
            "high": {
                "badge": "BREAKING",
                "badge_color": RAFIQ_COLORS["danger"],
                "title_color": RAFIQ_COLORS["primary"],
                "size": Pt(18),
            },
            "medium": {
                "badge": "TRENDING",
                "badge_color": RAFIQ_COLORS["warning"],
                "title_color": RAFIQ_COLORS["primary"],
                "size": Pt(16),
            },
            "low": {
                "badge": "UPDATE",
                "badge_color": RAFIQ_COLORS["muted"],
                "title_color": RAFIQ_COLORS["text"],
                "size": Pt(15),
            },
        }

        for topic_name, items in grouped.items():
            # Add Topic Header
            header_p = doc.add_paragraph()
            header_p.paragraph_format.space_before = Pt(15)
            header_p.paragraph_format.space_after = Pt(10)
            
            # Stylized background ribbon for topic
            p_pr = header_p._p.get_or_add_pPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:val"), "clear")
            shd.set(qn("w:fill"), "1F3864") # Dark Blue
            p_pr.append(shd)
            
            h_run = header_p.add_run(f"  {topic_name.upper()}  ")
            h_run.bold = True
            h_run.font.size = Pt(14)
            h_run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

            for i, item in enumerate(items):
                cfg = importance_config.get(item.get("importance", "low"), importance_config["low"])
                image_url = item.get("image", "") or item.get("image_url", "")
                img_path = self._download_image(image_url) if image_url else ""
                has_image = bool(img_path)
                card = doc.add_table(rows=1, cols=1)
                card.alignment = WD_TABLE_ALIGNMENT.CENTER
                self._set_card_border(card, RAFIQ_COLORS["light"])
                content_cell = card.rows[0].cells[0]
                self._set_cell_margins(content_cell, top=80, bottom=80, left=100, right=100)

                if has_image:
                    self._remove_cell_borders(content_cell)
                    img_p = content_cell.paragraphs[0]
                    img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    img_p.paragraph_format.space_before = Pt(2)
                    img_p.paragraph_format.space_after = Pt(4)
                    try:
                        run = img_p.add_run()
                        run.add_picture(img_path, width=Inches(5.8), height=Inches(3.0))
                    except Exception:
                        has_image = False

                badge_p = content_cell.paragraphs[0]
                if has_image:
                    badge_p = content_cell.add_paragraph()
                badge_p.paragraph_format.space_before = Pt(2)
                badge_p.paragraph_format.space_after = Pt(3)
                badge_run = badge_p.add_run(cfg["badge"] + "  ")
                badge_run.bold = True
                badge_run.font.size = Pt(8)
                bh, bs, bv = self._hex_to_int(cfg["badge_color"])
                badge_run.font.color.rgb = RGBColor(bh, bs, bv)

                source_date = self._format_to_egypt_time(item.get("date", ""))
                source_run = badge_p.add_run(item.get("source", "") + "  •  " + source_date)
                source_run.font.size = Pt(9)
                source_run.italic = True
                source_run.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)

                title_p = content_cell.add_paragraph()
                title_p.paragraph_format.space_before = Pt(0)
                title_p.paragraph_format.space_after = Pt(2)
                h, s, v = self._hex_to_int(cfg["title_color"])
                title_run = title_p.add_run(item.get("title", ""))
                title_run.bold = True
                title_run.font.size = cfg["size"]
                title_run.font.color.rgb = RGBColor(h, s, v)

                excerpt_text = item.get("article_excerpt", "")
                if excerpt_text:
                    excerpt_title = content_cell.add_paragraph()
                    excerpt_title.paragraph_format.space_before = Pt(3)
                    excerpt_title.paragraph_format.space_after = Pt(1)
                    ex_run = excerpt_title.add_run("Article Excerpt")
                    ex_run.bold = True
                    ex_run.font.size = Pt(11)
                    ex_run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

                    self._render_markdown_content(content_cell, excerpt_text)

                summary_text = item.get("summary", "") or "No summary available."
                summary_lines = summary_text.splitlines()
                summary_body = summary_text

                if summary_lines and summary_lines[0].strip().lower().startswith("summary"):
                    summary_body = "\n".join(summary_lines[1:]).strip()

                summary_title = content_cell.add_paragraph()
                summary_title.paragraph_format.space_before = Pt(3)
                summary_title.paragraph_format.space_after = Pt(1)
                st_run = summary_title.add_run("Summary")
                st_run.bold = True
                st_run.font.size = Pt(11)
                st_run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

                self._render_markdown_content(content_cell, summary_body or "No summary available.")

                takeaways = item.get("takeaways") or self._build_key_takeaways(summary_text, item.get("title", ""), item.get("source", ""))
                if takeaways:
                    takeaways_title = content_cell.add_paragraph()
                    takeaways_title.paragraph_format.space_before = Pt(4)
                    takeaways_title.paragraph_format.space_after = Pt(2)
                    tt_run = takeaways_title.add_run("Key Takeaways")
                    tt_run.bold = True
                    tt_run.font.size = Pt(11)
                    tt_run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

                    for bullet in takeaways:
                        p = content_cell.add_paragraph()
                        p.paragraph_format.space_before = Pt(0)
                        p.paragraph_format.space_after = Pt(0)
                        p.paragraph_format.left_indent = Inches(0.15)
                        p.add_run("• ")
                        r = p.add_run(bullet)
                        r.font.size = Pt(10)
                        r.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)

                url_label_p = content_cell.add_paragraph()
                url_label_p.paragraph_format.space_before = Pt(4)
                url_label_p.paragraph_format.space_after = Pt(0)
                url_label_run = url_label_p.add_run("Read more: ")
                url_label_run.bold = True
                url_label_run.font.size = Pt(9)
                url_label_run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

                full_url = item.get("url", "")
                if full_url:
                    self._add_hyperlink(
                        url_label_p,
                        full_url,
                        f"Open full article on {item.get('source', 'the source')}",
                    )

                if i < len(items) - 1:
                    spacer = doc.add_paragraph()
                    spacer.paragraph_format.space_before = Pt(2)
                    spacer.paragraph_format.space_after = Pt(4)

    def _build_trending_topics(self, doc, data):
        if not data.news_items:
            return

        section_p = doc.add_paragraph()
        section_p.paragraph_format.space_before = Pt(8)
        s_run = section_p.add_run("TRENDING TOPICS")
        s_run.bold = True
        s_run.font.size = Pt(12)
        s_run.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)

        topics_p = doc.add_paragraph()
        topics_p.paragraph_format.space_after = Pt(8)

        colors_cycle = [
            RAFIQ_COLORS["secondary"],
            RAFIQ_COLORS["accent"],
            RAFIQ_COLORS["success"],
            RAFIQ_COLORS["warning"],
            RAFIQ_COLORS["danger"],
        ]

        topics_to_show = data.trending_topics if getattr(data, "trending_topics", None) else []
        if not topics_to_show:
            seen = set()
            count = 0
            for item in data.news_items:
                words = item.get("title", "").split()
                for word in words:
                    if len(word) > 4 and word not in seen and word[0].isupper():
                        seen.add(word)
                        topics_to_show.append(word)
                        count += 1
                        if count >= 15:
                            break
                if count >= 15:
                    break

        for i, word in enumerate(topics_to_show):
            h, s, v = self._hex_to_int(colors_cycle[i % len(colors_cycle)])
            run = topics_p.add_run(f" #{word.replace(' ', '')} ")
            run.bold = True
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(h, s, v)

    def _build_footer(self, doc, data):
        footer_p = doc.add_paragraph()
        footer_p.paragraph_format.space_before = Pt(12)

        p_pr = footer_p._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        top = OxmlElement("w:top")
        top.set(qn("w:val"), "single")
        top.set(qn("w:sz"), "4")
        top.set(qn("w:color"), RAFIQ_COLORS["muted"])
        p_bdr.append(top)
        p_pr.append(p_bdr)

        left_run = footer_p.add_run("Generated by Rafiq AI Assistant  •  Intelligence Report")
        left_run.font.size = Pt(8)
        left_run.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)

    def _download_image(self, url: str) -> str:
        if not url:
            return ""
        try:
            if url.startswith("//"):
                url = "https:" + url
            r = requests.get(
                url,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
                allow_redirects=True,
                stream=True,
            )
            if r.status_code == 200:
                ctype = (r.headers.get("Content-Type") or "").lower()
                if "image" not in ctype:
                    return ""
                ext = ".jpg"
                if "png" in ctype or ".png" in url.lower():
                    ext = ".png"
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
                total = 0
                for chunk in r.iter_content(chunk_size=8192):
                    if not chunk:
                        continue
                    tmp.write(chunk)
                    total += len(chunk)
                    if total > 8 * 1024 * 1024:
                        break
                tmp.close()
                if total > 1024:
                    kind = imghdr.what(tmp.name)
                    if kind in ("jpeg", "png"):
                        if self._is_usable_image(tmp.name):
                            return tmp.name
        except Exception:
            pass
        return ""

    def _is_usable_image(self, path: str) -> bool:
        try:
            with Image.open(path) as img:
                width, height = img.size
                if width < 320 or height < 180:
                    return False

                # Filter near-solid placeholder images (commonly black/blank rectangles).
                stat = ImageStat.Stat(img.convert("RGB"))
                variance = sum(stat.var) / max(len(stat.var), 1)
                if variance < 30:
                    return False
            return True
        except Exception:
            return False

    def _format_to_egypt_time(self, value: str) -> str:
        if not value:
            return datetime.now(ZoneInfo("Africa/Cairo")).strftime("%a, %d %b %Y %H:%M Cairo")

        raw = value.strip()
        formats = [
            "%Y-%m-%dT%H:%M:%S.%fZ",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%a, %d %b %Y %H:%M:%S %Z",
            "%a, %d %b %Y %H:%M:%S %z",
            "%Y-%m-%dT%H:%M:%S%z",
        ]

        for fmt in formats:
            try:
                dt = datetime.strptime(raw, fmt)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                cairo_dt = dt.astimezone(ZoneInfo("Africa/Cairo"))
                return cairo_dt.strftime("%a, %d %b %Y %H:%M Cairo")
            except Exception:
                continue

        return raw

    def _render_markdown_content(self, cell, text: str):
        lines = (text or "").splitlines()
        in_code = False
        code_lines = []

        for raw_line in lines:
            line = raw_line.rstrip()
            stripped = line.strip()

            if stripped.startswith("```"):
                if in_code and code_lines:
                    self._add_code_block(cell, "\n".join(code_lines))
                    code_lines = []
                    in_code = False
                else:
                    in_code = True
                continue

            if in_code:
                code_lines.append(line)
                continue

            if not stripped:
                continue

            # Hide markdown image syntax and keep prose clean.
            if re.match(r"^!\[[^\]]*\]\([^\)]+\)$", stripped):
                continue

            if stripped.startswith("### "):
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(4)
                p.paragraph_format.space_after = Pt(3)
                r = p.add_run(stripped[4:].strip())
                r.bold = True
                r.font.size = Pt(12)
                r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
                continue

            if stripped.startswith("## "):
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(5)
                p.paragraph_format.space_after = Pt(3)
                r = p.add_run(stripped[3:].strip())
                r.bold = True
                r.font.size = Pt(13)
                r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
                continue

            if stripped.startswith("# "):
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(4)
                r = p.add_run(stripped[2:].strip())
                r.bold = True
                r.font.size = Pt(14)
                r.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
                continue

            if stripped.startswith(">"):
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(3)
                p.paragraph_format.left_indent = Inches(0.2)
                r = p.add_run(stripped.lstrip("> ").strip())
                r.italic = True
                r.font.size = Pt(10)
                r.font.color.rgb = RGBColor(0x5A, 0x5A, 0x5A)
                continue

            bullet_match = re.match(r"^[-*]\s+(.+)$", stripped)
            if bullet_match:
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.left_indent = Inches(0.15)
                p.add_run("• ")
                self._add_inline_markdown(p, bullet_match.group(1).strip())
                continue

            numbered_match = re.match(r"^\d+\.\s+(.+)$", stripped)
            if numbered_match:
                p = cell.add_paragraph()
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(2)
                self._add_inline_markdown(p, stripped)
                continue

            p = cell.add_paragraph()
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.15
            self._add_inline_markdown(p, stripped)

        if in_code and code_lines:
            self._add_code_block(cell, "\n".join(code_lines))

    def _clean_text(self, text: str) -> str:
        if not text:
            return ""
        out = text
        out = re.sub(r"```.*?```", " ", out, flags=re.S)
        out = re.sub(r"!\[[^\]]*\]\([^\)]+\)", " ", out)
        out = re.sub(r"\[(.*?)\]\((https?://[^\)]+)\)", r"\1", out)
        out = re.sub(r"\s+", " ", out)
        return out.strip()

    def _split_sentences(self, text: str) -> List[str]:
        parts = re.split(r"(?<=[.!?])\s+", text)
        cleaned = []
        for part in parts:
            s = part.strip()
            if len(s) < 20:
                continue
            cleaned.append(s)
        return cleaned

    def _important_terms(self, text: str) -> List[str]:
        tokens = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9_\-\.]{2,}", text.lower())
        stop = {
            "the", "and", "for", "with", "from", "that", "this", "have", "will", "are", "was", "were",
            "into", "over", "than", "then", "also", "more", "less", "very", "just", "today", "news",
            "update", "updates", "latest", "new", "what", "why", "how", "when", "where", "who", "because",
            "about", "their", "them", "they", "our", "your", "you", "its", "his", "her", "she", "him",
            "been", "can", "could", "should", "would", "may", "might", "must", "not", "only", "also",
        }
        filtered = []
        for t in tokens:
            if len(t) < 4:
                continue
            if t in stop:
                continue
            filtered.append(t)
        return list(dict.fromkeys(filtered))[:24]

    def _score_sentence(self, sentence: str, terms: List[str], position: int) -> float:
        s = sentence.lower()
        score = 0.0
        if position == 0:
            score += 1.2
        if len(sentence) < 40:
            score -= 0.4
        if len(sentence) > 260:
            score -= 0.2
        for term in terms:
            if term in s:
                score += 1.5
        if re.search(r"\b\d{2,}%\b|\b\d+(?:\.\d+)?x\b|\b\d{4}\b", sentence):
            score += 0.7
        if any(k in s for k in ["benchmark", "api", "sdk", "release", "deploy", "inference", "ollama", "llm", "rag", "agent", "open source"]):
            score += 0.8
        return score

    def _normalize_summary_output(self, text: str, max_words: int = 120) -> str:
        clean = self._clean_text(text)
        if not clean:
            return ""
        words = clean.split()
        if len(words) <= max_words:
            return clean
        return " ".join(words[:max_words]).rstrip(".,;:") + "..."

    def _build_key_takeaways(self, text: str, title: str, source: str) -> List[str]:
        cleaned = self._clean_text(text)
        if not cleaned:
            return []

        sentences = self._split_sentences(cleaned)
        if not sentences:
            return []

        terms = self._important_terms(f"{title} {source}")
        scored = []
        for idx, sentence in enumerate(sentences):
            score = self._score_sentence(sentence, terms, idx)
            score += min(len(sentence) / 120.0, 1.0) * 0.3
            scored.append((score, idx, sentence))

        scored.sort(key=lambda item: (item[0], -item[1]), reverse=True)
        picked = []
        seen = set()
        for _, idx, sentence in scored:
            if idx in seen:
                continue
            bullet = self._normalize_summary_output(sentence, max_words=26)
            if bullet:
                picked.append(bullet)
                seen.add(idx)
            if len(picked) >= 3:
                break

        if len(picked) < 3:
            fallback_words = [
                self._normalize_summary_output(sent, max_words=26)
                for sent in sentences[:3]
            ]
            for item in fallback_words:
                if item and item not in picked:
                    picked.append(item)
                if len(picked) >= 3:
                    break

        return picked[:3]

    def _add_code_block(self, cell, code_text: str):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.left_indent = Inches(0.1)
        p_pr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "F4F6F8")
        p_pr.append(shd)
        run = p.add_run(code_text.strip())
        run.font.name = "Consolas"
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)

    def _add_inline_markdown(self, paragraph, text: str):
        pattern = re.compile(r"(\[([^\]]+)\]\((https?://[^\)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|__([^_]+)__|\*([^*]+)\*)")
        cursor = 0

        for match in pattern.finditer(text):
            if match.start() > cursor:
                plain = paragraph.add_run(self._strip_markdown(text[cursor:match.start()]))
                plain.font.size = Pt(11)
                plain.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)

            full = match.group(0)
            link_text = match.group(2)
            link_url = match.group(3)
            code_text = match.group(4)
            bold_text = match.group(5) or match.group(6)
            italic_text = match.group(7)

            if link_text and link_url:
                self._add_hyperlink(paragraph, link_url, link_text)
            elif code_text:
                r = paragraph.add_run(code_text)
                r.font.name = "Consolas"
                r.font.size = Pt(10)
                r.font.color.rgb = RGBColor(0x8A, 0x2B, 0x06)
            elif bold_text:
                r = paragraph.add_run(bold_text)
                r.bold = True
                r.font.size = Pt(11)
                r.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)
            elif italic_text:
                r = paragraph.add_run(italic_text)
                r.italic = True
                r.font.size = Pt(11)
                r.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)
            else:
                r = paragraph.add_run(self._strip_markdown(full))
                r.font.size = Pt(11)
                r.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)

            cursor = match.end()

        if cursor < len(text):
            tail = paragraph.add_run(self._strip_markdown(text[cursor:]))
            tail.font.size = Pt(11)
            tail.font.color.rgb = RGBColor(0x2C, 0x2C, 0x2C)

    def _strip_markdown(self, text: str) -> str:
        out = text
        out = re.sub(r"\*\*(.*?)\*\*", r"\1", out)
        out = re.sub(r"__(.*?)__", r"\1", out)
        out = re.sub(r"\*(.*?)\*", r"\1", out)
        out = re.sub(r"`([^`]+)`", r"\1", out)
        out = re.sub(r"\[(.*?)\]\((https?://[^\)]+)\)", r"\1", out)
        return out

    def _set_cell_background(self, cell, color: str):
        tc = cell._tc
        tc_pr = tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        clean = color.lstrip("#")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), clean)
        tc_pr.append(shd)

    def _set_cell_margins(self, cell, top=80, bottom=80, left=120, right=120):
        tc = cell._tc
        tc_pr = tc.get_or_add_tcPr()
        tc_mar = tc_pr.first_child_found_in("w:tcMar")
        if tc_mar is None:
            tc_mar = OxmlElement("w:tcMar")
            tc_pr.append(tc_mar)
        for m, v in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
            node = tc_mar.find(qn(f"w:{m}"))
            if node is None:
                node = OxmlElement(f"w:{m}")
                tc_mar.append(node)
            node.set(qn("w:w"), str(v))
            node.set(qn("w:type"), "dxa")

    def _remove_cell_borders(self, cell):
        tc = cell._tc
        tc_pr = tc.get_or_add_tcPr()
        tc_borders = OxmlElement("w:tcBorders")
        for side in ["top", "left", "bottom", "right"]:
            b = OxmlElement(f"w:{side}")
            b.set(qn("w:val"), "nil")
            tc_borders.append(b)
        tc_pr.append(tc_borders)

    def _set_card_border(self, table, color: str):
        tbl = table._tbl
        tbl_pr = tbl.find(qn("w:tblPr"))
        if tbl_pr is None:
            tbl_pr = OxmlElement("w:tblPr")
            tbl.insert(0, tbl_pr)
        tbl_borders = OxmlElement("w:tblBorders")
        clean = color.lstrip("#")
        for side in ["top", "left", "bottom", "right"]:
            b = OxmlElement(f"w:{side}")
            b.set(qn("w:val"), "single")
            b.set(qn("w:sz"), "2")
            b.set(qn("w:color"), clean)
            tbl_borders.append(b)
        tbl_pr.append(tbl_borders)

    def _hex_to_int(self, hex_color: str):
        h = hex_color.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))

    def _add_hyperlink(self, paragraph, url: str, text: str):
        if not url:
            plain = paragraph.add_run("No source URL")
            plain.font.size = Pt(9)
            plain.font.color.rgb = RGBColor(0x7F, 0x7F, 0x7F)
            return

        part = paragraph.part
        r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)

        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), r_id)

        new_run = OxmlElement("w:r")
        r_pr = OxmlElement("w:rPr")

        c = OxmlElement("w:color")
        c.set(qn("w:val"), "2E75B6")
        r_pr.append(c)

        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        r_pr.append(u)

        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), "18")
        r_pr.append(sz)

        new_run.append(r_pr)
        text_el = OxmlElement("w:t")
        text_el.text = text
        new_run.append(text_el)
        hyperlink.append(new_run)
        paragraph._p.append(hyperlink)

