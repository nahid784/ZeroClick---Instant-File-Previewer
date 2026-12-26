"""Office & rich document previewers (DOCX, XLSX, PPTX, ODT/ODS/ODP, EPUB, RTF)."""

from __future__ import annotations

import html
import os
import re
import xml.etree.ElementTree as ET
import zipfile

from PySide6.QtWidgets import (
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

OFFICE_EXTENSIONS = {
    ".docx", ".docm", ".xlsx", ".xlsm", ".xltx", ".pptx", ".ppsx",
    ".odt", ".ods", ".odp", ".epub", ".rtf",
}


class OfficePreviewWidget(BasePreviewWidget):
    category_label = "Document"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._content: QWidget | None = None

    def _set_content(self, widget: QWidget) -> None:
        if self._content is not None:
            self._layout.removeWidget(self._content)
            self._content.deleteLater()
        self._content = widget
        self._layout.addWidget(widget, 1)

    def _make_browser(self, html_body: str) -> QTextBrowser:
        p = self.palette
        tb = QTextBrowser(self)
        tb.setOpenExternalLinks(True)
        tb.setStyleSheet(
            f"QTextBrowser {{ background-color: {p.bg_input}; color: {p.text}; border: none; padding: 12px; }}"
        )
        tb.setHtml(
            f"<html><head><style>"
            f"body {{ background:{p.bg_input}; color:{p.text}; font-family:'Segoe UI',sans-serif; font-size:10pt; line-height:1.5; }}"
            f"h1, h2, h3 {{ color:{p.accent}; margin-top:12px; margin-bottom:4px; }}"
            f"table {{ border-collapse:collapse; width:100%; margin:8px 0; }}"
            f"th, td {{ border:1px solid {p.border}; padding:5px 8px; }}"
            f"th {{ background:{p.bg_header}; color:{p.accent}; }}"
            f".slide {{ background:{p.bg_elevated}; border:1px solid {p.border}; border-radius:8px; padding:12px; margin-bottom:14px; }}"
            f".slide-num {{ color:{p.accent}; font-weight:700; font-size:9pt; margin-bottom:4px; }}"
            f".note {{ color:{p.text_muted}; font-style:italic; font-size:9pt; margin-top:8px; border-top:1px solid {p.border}; padding-top:5px; }}"
            f"</style></head><body>{html_body}</body></html>"
        )
        return tb

    def _load_docx(self, path: str) -> tuple[QWidget, str]:
        import docx
        doc = docx.Document(path)
        parts: list[str] = []
        para_count = 0
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            para_count += 1
            style_name = (para.style.name if para.style else "").lower()
            esc = html.escape(text)
            if "heading 1" in style_name or style_name == "title":
                parts.append(f"<h1>{esc}</h1>")
            elif "heading 2" in style_name:
                parts.append(f"<h2>{esc}</h2>")
            elif "heading" in style_name:
                parts.append(f"<h3>{esc}</h3>")
            elif "list" in style_name:
                parts.append(f"<p style='margin-left:16px;'>• {esc}</p>")
            else:
                parts.append(f"<p>{esc}</p>")

        for table in doc.tables[:20]:
            parts.append("<table>")
            for r_idx, row in enumerate(table.rows[:80]):
                tag = "th" if r_idx == 0 else "td"
                cells = "".join(f"<{tag}>{html.escape(c.text.strip())}</{tag}>" for c in row.cells)
                parts.append(f"<tr>{cells}</tr>")
            parts.append("</table>")

        body = "\n".join(parts) or "<p><i>(Empty document)</i></p>"
        return self._make_browser(body), f"DOCX  ·  {para_count} paragraphs  ·  {len(doc.tables)} tables"

    def _load_xlsx(self, path: str) -> tuple[QWidget, str]:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        tabs = QTabWidget(self)
        tabs.setStyleSheet("QTabWidget::pane { border: none; }")
        max_rows = 250
        max_cols = 40
        for name in wb.sheetnames[:20]:
            ws = wb[name]
            table = QTableWidget()
            table.setAlternatingRowColors(True)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
            table.setStyleSheet("border: none;")
            rows = []
            for idx, row in enumerate(ws.iter_rows(values_only=True)):
                if idx >= max_rows:
                    break
                rows.append(row[:max_cols])
            if rows:
                ncols = max(len(r) for r in rows)
                table.setColumnCount(ncols)
                table.setRowCount(len(rows))
                for r, row in enumerate(rows):
                    for c, val in enumerate(row):
                        txt = "" if val is None else str(val)
                        table.setItem(r, c, QTableWidgetItem(txt))
                table.resizeColumnsToContents()
                for c in range(ncols):
                    if table.columnWidth(c) > 220:
                        table.setColumnWidth(c, 220)
            tabs.addTab(table, name)
        sheet_count = len(wb.sheetnames)
        wb.close()
        return tabs, f"Excel  ·  {sheet_count} sheet(s)"

    def _load_pptx(self, path: str) -> tuple[QWidget, str]:
        from pptx import Presentation
        prs = Presentation(path)
        parts: list[str] = []
        for idx, slide in enumerate(prs.slides, start=1):
            block = [f"<div class='slide'><div class='slide-num'>SLIDE {idx} / {len(prs.slides)}</div>"]
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for p in shape.text_frame.paragraphs:
                        t = p.text.strip()
                        if t:
                            block.append(f"<p>{html.escape(t)}</p>")
                if shape.has_table:
                    block.append("<table>")
                    for r in shape.table.rows:
                        block.append("<tr>" + "".join(f"<td>{html.escape(c.text.strip())}</td>" for c in r.cells) + "</tr>")
                    block.append("</table>")
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    block.append(f"<div class='note'>Notes: {html.escape(notes)}</div>")
            block.append("</div>")
            parts.append("\n".join(block))
        return self._make_browser("\n".join(parts) or "<p><i>(No slides)</i></p>"), f"PowerPoint  ·  {len(prs.slides)} slides"

    def _load_odf(self, path: str, ext: str) -> tuple[QWidget, str]:
        with zipfile.ZipFile(path, "r") as zf:
            xml_data = zf.read("content.xml")
        root = ET.fromstring(xml_data)
        texts: list[str] = []
        for el in root.iter():
            tag = el.tag.split("}")[-1]
            if tag in ("h", "p") and el.text:
                t = "".join(el.itertext()).strip()
                if t:
                    texts.append(f"<h2>{html.escape(t)}</h2>" if tag == "h" else f"<p>{html.escape(t)}</p>")
        body = "\n".join(texts[:600]) or "<p><i>(Empty OpenDocument)</i></p>"
        return self._make_browser(body), f"{ext.upper().lstrip('.')} OpenDocument"

    def _load_epub(self, path: str) -> tuple[QWidget, str]:
        parts: list[str] = []
        with zipfile.ZipFile(path, "r") as zf:
            html_files = sorted(n for n in zf.namelist() if n.lower().endswith((".xhtml", ".html", ".htm")))
            for name in html_files[:8]:
                try:
                    raw = zf.read(name).decode("utf-8", errors="replace")
                    body_m = re.search(r"<body[^>]*>(.*?)</body>", raw, flags=re.S | re.I)
                    parts.append(body_m.group(1) if body_m else raw)
                except Exception:
                    continue
        body = "<hr>".join(parts) or "<p><i>(Could not extract EPUB content)</i></p>"
        return self._make_browser(body), f"EPUB E-Book  ·  {len(html_files)} chapters"

    def _load_rtf(self, path: str) -> tuple[QWidget, str]:
        raw = open(path, "rb").read(256 * 1024).decode("latin-1", errors="replace")
        # Lightweight RTF control-word stripper
        text = re.sub(r"\\par[d]?", "\n", raw)
        text = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes.fromhex(m.group(1)).decode("cp1252", errors="replace"), text)
        text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
        text = re.sub(r"\{\*?\\[^{}]*\}", "", text)
        text = text.replace("{", "").replace("}", "").strip()
        return self._make_browser(f"<pre style='white-space:pre-wrap; font-family:Segoe UI,sans-serif;'>{html.escape(text)}</pre>"), "RTF Document"

    def load_path(self, path: str) -> None:
        ext = os.path.splitext(path)[1].lower()
        size_str = format_size(os.path.getsize(path)) if os.path.exists(path) else ""
        try:
            if ext in (".docx", ".docm"):
                w, info = self._load_docx(path)
            elif ext in (".xlsx", ".xlsm", ".xltx"):
                w, info = self._load_xlsx(path)
            elif ext in (".pptx", ".ppsx"):
                w, info = self._load_pptx(path)
            elif ext in (".odt", ".ods", ".odp"):
                w, info = self._load_odf(path, ext)
            elif ext == ".epub":
                w, info = self._load_epub(path)
            elif ext == ".rtf":
                w, info = self._load_rtf(path)
            else:
                w, info = self._make_browser("<p>Unsupported document format.</p>"), ext.upper().lstrip(".")
        except Exception as exc:
            w = self._make_browser(f"<p style='color:{self.palette.danger};'>Could not preview document: {html.escape(str(exc))}</p>")
            info = f"{ext.upper().lstrip('.')} Error"

        self._set_content(w)
        self.set_footer_summary(f"{info}  ·  {size_str}")
