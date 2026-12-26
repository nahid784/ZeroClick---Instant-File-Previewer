"""Text, source code (Pygments), Markdown, HTML, JSON, and CSV/TSV previewer."""

from __future__ import annotations

import csv
import html
import io
import json
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

MARKDOWN_EXTENSIONS = {".md", ".markdown", ".mdown", ".mkd"}
HTML_EXTENSIONS = {".html", ".htm", ".xhtml"}
CSV_EXTENSIONS = {".csv", ".tsv"}
JSON_EXTENSIONS = {".json", ".jsonl", ".geojson", ".ipynb"}

CODE_TEXT_EXTENSIONS = {
    ".txt", ".log", ".rst", ".adoc", ".xml", ".css", ".scss", ".sass", ".less",
    ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".py", ".pyw", ".pyi",
    ".java", ".kt", ".kts", ".c", ".h", ".cpp", ".cc", ".cxx", ".hpp", ".hxx",
    ".cs", ".vb", ".fs", ".go", ".rs", ".rb", ".php", ".pl", ".pm", ".lua",
    ".r", ".sql", ".sh", ".bash", ".zsh", ".fish", ".ps1", ".psm1", ".bat",
    ".cmd", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".env",
    ".properties", ".gitignore", ".gitattributes", ".dockerignore", ".dockerfile",
    ".gradle", ".swift", ".dart", ".scala", ".groovy", ".ex", ".exs", ".erl",
    ".hs", ".clj", ".zig", ".nim", ".asm", ".s", ".v", ".sv", ".vhd", ".tex",
    ".bib", ".graphql", ".gql", ".proto", ".tf", ".hcl", ".vue", ".svelte",
    ".astro", ".diff", ".patch", ".srt", ".vtt", ".ass", ".ssa", ".lrc",
    ".reg", ".inf", ".nfo", ".editorconfig", ".csproj", ".vbproj", ".sln",
    ".vcxproj", ".cmake", ".plist", ".lock", ".sum", ".manifest", ".spec",
    ".csv", ".tsv", ".json", ".jsonl", ".geojson", ".ipynb", ".md", ".markdown",
    ".mdown", ".mkd", ".html", ".htm", ".xhtml", ".iss", ".nsi", ".ahk",
}

SPECIAL_FILENAMES = {
    "dockerfile", "makefile", "cmakelists.txt", "jenkinsfile", "vagrantfile",
    "procfile", "license", "readme", "changelog", "authors", "contributing",
    ".env", ".gitignore", ".gitattributes", ".editorconfig", ".babelrc",
    ".eslintrc", ".prettierrc", ".npmrc",
}


def _read_text_limited(path: str, max_kb: int) -> tuple[str, bool, str]:
    max_bytes = max(32, max_kb) * 1024
    size = os.path.getsize(path) if os.path.exists(path) else 0
    truncated = size > max_bytes
    with open(path, "rb") as f:
        raw = f.read(max_bytes)

    encoding = "utf-8"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
        text = raw.decode(encoding, errors="replace")
    elif raw.startswith(b"\xef\xbb\xbf"):
        encoding = "utf-8-sig"
        text = raw.decode(encoding, errors="replace")
    else:
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            encoding = "latin-1"
            text = raw.decode("latin-1", errors="replace")
    return text, truncated, encoding


class TextCodePreviewWidget(BasePreviewWidget):
    category_label = "Text / Code"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._current_path = ""
        self._raw_text = ""
        self._mode = "code"  # code | markdown | html | csv
        self._rendered = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Toolbar (shown for toggleable modes like Markdown / HTML / JSON)
        self._toolbar = QWidget()
        self._toolbar.setStyleSheet(
            f"background-color: {palette.bg_header}; border-bottom: 1px solid {palette.border};"
        )
        tl = QHBoxLayout(self._toolbar)
        tl.setContentsMargins(10, 5, 10, 5)
        tl.setSpacing(6)

        self._mode_lbl = QLabel("")
        self._mode_lbl.setStyleSheet(f"color: {palette.text_muted}; border: none; font-size: 8.5pt;")
        tl.addWidget(self._mode_lbl)
        tl.addStretch(1)

        self._toggle_btn = QPushButton("View Source")
        self._toggle_btn.clicked.connect(self._toggle_view)
        tl.addWidget(self._toggle_btn)

        self._toolbar.hide()
        layout.addWidget(self._toolbar)

        self._stack = QStackedWidget(self)

        # Page 0: Rich HTML/Highlighted browser
        self._browser = QTextBrowser(self)
        self._browser.setOpenExternalLinks(True)
        self._browser.setStyleSheet(
            f"QTextBrowser {{ background-color: {palette.bg_input}; color: {palette.text}; "
            f"border: none; padding: 8px; }}"
        )
        self._stack.addWidget(self._browser)

        # Page 1: CSV / TSV table grid
        self._table = QTableWidget(self)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setStyleSheet("border: none;")
        self._stack.addWidget(self._table)

        layout.addWidget(self._stack, 1)

    def _toggle_view(self) -> None:
        self._rendered = not self._rendered
        self._render_current()

    def _highlight_html(self, code: str, path: str, force_lexer: str | None = None) -> str:
        p = self.palette
        font_sz = int(self.settings.get("code_font_size", 10))
        wrap = "pre-wrap" if self.settings.get("code_word_wrap", False) else "pre"
        show_ln = bool(self.settings.get("code_line_numbers", True))

        try:
            from pygments import highlight
            from pygments.formatters import HtmlFormatter
            from pygments.lexers import get_lexer_by_name, get_lexer_for_filename, TextLexer

            if force_lexer:
                lexer = get_lexer_by_name(force_lexer)
            else:
                try:
                    lexer = get_lexer_for_filename(os.path.basename(path), code[:4096])
                except Exception:
                    lexer = TextLexer()

            fmt = HtmlFormatter(
                style=p.pygments_style,
                noclasses=True,
                linenos="inline" if show_ln else False,
                nobackground=True,
            )
            body = highlight(code, lexer, fmt)
            return (
                f"<html><head><style>"
                f"body {{ background:{p.bg_input}; color:{p.text}; font-family:'Cascadia Code','Consolas','Courier New',monospace; "
                f"font-size:{font_sz}pt; margin:4px; white-space:{wrap}; }}"
                f"pre {{ margin:0; white-space:{wrap}; }}"
                f".linenos {{ color:{p.text_muted}; padding-right:12px; }}"
                f"</style></head><body>{body}</body></html>"
            )
        except Exception:
            esc = html.escape(code)
            return (
                f"<html><body style='background:{p.bg_input}; color:{p.text}; "
                f"font-family:Consolas,monospace; font-size:{font_sz}pt;'>"
                f"<pre style='white-space:{wrap};'>{esc}</pre></body></html>"
            )

    def _render_markdown(self, text: str) -> str:
        p = self.palette
        try:
            import markdown
            body = markdown.markdown(
                text,
                extensions=["fenced_code", "tables", "nl2br", "sane_lists"],
            )
        except Exception:
            body = f"<pre>{html.escape(text)}</pre>"

        return (
            f"<html><head><style>"
            f"body {{ background:{p.bg_input}; color:{p.text}; font-family:'Segoe UI',sans-serif; font-size:10pt; line-height:1.5; padding:12px; }}"
            f"h1, h2, h3, h4 {{ color:{p.accent}; margin-top:14px; margin-bottom:6px; }}"
            f"a {{ color:{p.accent_hover}; }}"
            f"code {{ background:{p.bg_elevated}; padding:2px 5px; border-radius:4px; font-family:Consolas,monospace; font-size:9.5pt; }}"
            f"pre {{ background:{p.bg_elevated}; border:1px solid {p.border}; padding:10px; border-radius:6px; font-family:Consolas,monospace; font-size:9pt; }}"
            f"table {{ border-collapse:collapse; width:100%; margin:8px 0; }}"
            f"th, td {{ border:1px solid {p.border}; padding:6px 8px; }}"
            f"th {{ background:{p.bg_header}; color:{p.accent}; }}"
            f"blockquote {{ border-left:3px solid {p.accent}; padding-left:10px; color:{p.text_muted}; margin-left:0; }}"
            f"hr {{ border:none; border-top:1px solid {p.border}; }}"
            f"</style></head><body>{body}</body></html>"
        )

    def _render_csv(self, text: str, delimiter: str) -> tuple[int, int]:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = []
        max_rows = 300
        max_cols = 0
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                break
            rows.append(row)
            if len(row) > max_cols:
                max_cols = len(row)

        if not rows or max_cols == 0:
            self._table.setRowCount(0)
            self._table.setColumnCount(0)
            return 0, 0

        headers = rows[0]
        data_rows = rows[1:] if len(rows) > 1 else []
        self._table.clear()
        self._table.setColumnCount(max_cols)
        self._table.setHorizontalHeaderLabels(
            [headers[c] if c < len(headers) else f"Col {c + 1}" for c in range(max_cols)]
        )
        self._table.setRowCount(len(data_rows))
        for r, row in enumerate(data_rows):
            for c, val in enumerate(row):
                self._table.setItem(r, c, QTableWidgetItem(val))
        self._table.resizeColumnsToContents()
        for c in range(max_cols):
            if self._table.columnWidth(c) > 260:
                self._table.setColumnWidth(c, 260)
        return len(data_rows), max_cols

    def _render_current(self) -> None:
        if self._mode == "csv":
            if self._rendered:
                self._stack.setCurrentIndex(1)
                self._toggle_btn.setText("View Raw")
                return
            self._stack.setCurrentIndex(0)
            self._toggle_btn.setText("View Table")
            self._browser.setHtml(self._highlight_html(self._raw_text, self._current_path, force_lexer="text"))
            return

        self._stack.setCurrentIndex(0)
        if self._mode == "markdown":
            if self._rendered:
                self._toggle_btn.setText("View Source")
                self._browser.setHtml(self._render_markdown(self._raw_text))
            else:
                self._toggle_btn.setText("Render Markdown")
                self._browser.setHtml(self._highlight_html(self._raw_text, self._current_path, force_lexer="markdown"))
        elif self._mode == "html":
            if self._rendered:
                self._toggle_btn.setText("View Source")
                self._browser.setHtml(self._raw_text)
            else:
                self._toggle_btn.setText("Render HTML")
                self._browser.setHtml(self._highlight_html(self._raw_text, self._current_path, force_lexer="html"))
        elif self._mode == "json":
            self._toggle_btn.setText("View Raw" if self._rendered else "Pretty Format")
            txt = self._raw_text
            if self._rendered:
                try:
                    parsed = json.loads(self._raw_text)
                    txt = json.dumps(parsed, indent=2, ensure_ascii=False)
                except Exception:
                    pass
            self._browser.setHtml(self._highlight_html(txt, self._current_path, force_lexer="json"))
        else:
            self._browser.setHtml(self._highlight_html(self._raw_text, self._current_path))

    def load_path(self, path: str) -> None:
        self._current_path = path
        ext = os.path.splitext(path)[1].lower()
        size_str = format_size(os.path.getsize(path)) if os.path.exists(path) else ""
        max_kb = int(self.settings.get("max_text_preview_kb", 512))

        try:
            text, truncated, encoding = _read_text_limited(path, max_kb)
        except Exception as exc:
            self._toolbar.hide()
            self._stack.setCurrentIndex(0)
            self._browser.setPlainText(f"Could not read file:\n{exc}")
            self.set_footer_summary(f"Read Error  ·  {size_str}")
            return

        self._raw_text = text
        line_count = text.count("\n") + (1 if text else 0)
        trunc_note = " (truncated)" if truncated else ""

        if ext in MARKDOWN_EXTENSIONS:
            self._mode = "markdown"
            self._rendered = bool(self.settings.get("markdown_render_html", True))
            self._mode_lbl.setText("Markdown Document")
            self._toolbar.show()
            self._render_current()
        elif ext in HTML_EXTENSIONS:
            self._mode = "html"
            self._rendered = True
            self._mode_lbl.setText("HTML Document")
            self._toolbar.show()
            self._render_current()
        elif ext in CSV_EXTENSIONS:
            self._mode = "csv"
            self._rendered = True
            delim = "\t" if ext == ".tsv" else ","
            nrows, ncols = self._render_csv(text, delim)
            self._mode_lbl.setText(f"{'TSV' if ext == '.tsv' else 'CSV'} Table  ·  {nrows} rows × {ncols} cols")
            self._toolbar.show()
            self._stack.setCurrentIndex(1)
            self._toggle_btn.setText("View Raw")
        elif ext in JSON_EXTENSIONS:
            self._mode = "json"
            self._rendered = True
            self._mode_lbl.setText("JSON Data")
            self._toolbar.show()
            self._render_current()
        else:
            self._mode = "code"
            self._toolbar.hide()
            self._render_current()

        label = ext.upper().lstrip(".") or "TEXT"
        self.set_footer_summary(f"{label}  ·  {line_count:,} lines{trunc_note}  ·  {encoding}  ·  {size_str}")
