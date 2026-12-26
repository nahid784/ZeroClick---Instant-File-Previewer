"""SQLite database read-only previewer (.db, .sqlite, .sqlite3, .db3)."""

from __future__ import annotations

import os
import sqlite3
from urllib.parse import quote

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

DATABASE_EXTENSIONS = {".db", ".sqlite", ".sqlite3", ".db3"}


class DatabasePreviewWidget(BasePreviewWidget):
    category_label = "Database"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._path = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QWidget()
        bar.setStyleSheet(
            f"background-color: {palette.bg_header}; border-bottom: 1px solid {palette.border};"
        )
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 6, 10, 6)
        bl.setSpacing(8)

        lbl = QLabel("Table:")
        lbl.setStyleSheet(f"color: {palette.text_muted}; border: none;")
        bl.addWidget(lbl)

        self._combo = QComboBox()
        self._combo.setMinimumWidth(180)
        self._combo.currentTextChanged.connect(self._load_table)
        bl.addWidget(self._combo)

        self._info_lbl = QLabel("")
        self._info_lbl.setStyleSheet(f"color: {palette.text_muted}; border: none; font-size: 8.5pt;")
        bl.addWidget(self._info_lbl, 1)
        layout.addWidget(bar)

        self._table = QTableWidget(self)
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setStyleSheet("border: none;")
        layout.addWidget(self._table, 1)

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"file:{quote(self._path.replace(os.sep, '/'))}?mode=ro"
        return sqlite3.connect(uri, uri=True, timeout=2.0)

    def _load_table(self, table_name: str) -> None:
        if not table_name or not self._path:
            return
        try:
            with self._connect_ro() as conn:
                cur = conn.cursor()
                cur.execute(f'SELECT COUNT(*) FROM "{table_name}"')
                total = cur.fetchone()[0]
                cur.execute(f'SELECT * FROM "{table_name}" LIMIT 100')
                cols = [d[0] for d in (cur.description or [])]
                rows = cur.fetchall()
            self._table.clear()
            self._table.setColumnCount(len(cols))
            self._table.setHorizontalHeaderLabels(cols)
            self._table.setRowCount(len(rows))
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    if isinstance(val, bytes):
                        txt = f"<BLOB {len(val)} B>"
                    elif val is None:
                        txt = "NULL"
                    else:
                        txt = str(val)
                    self._table.setItem(r, c, QTableWidgetItem(txt))
            self._table.resizeColumnsToContents()
            self._info_lbl.setText(f"{total:,} rows (showing {len(rows)}) · {len(cols)} cols")
        except Exception as exc:
            self._info_lbl.setText(f"Error: {exc}")

    def load_path(self, path: str) -> None:
        self._path = path
        size_str = format_size(os.path.getsize(path)) if os.path.exists(path) else ""
        self._combo.blockSignals(True)
        self._combo.clear()
        try:
            with self._connect_ro() as conn:
                cur = conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                tables = [r[0] for r in cur.fetchall()]
            self._combo.addItems(tables)
            self._combo.blockSignals(False)
            if tables:
                self._load_table(tables[0])
            else:
                self._table.setRowCount(0)
                self._table.setColumnCount(0)
                self._info_lbl.setText("No tables found")
            self.set_footer_summary(f"SQLite DB  ·  {len(tables)} tables  ·  {size_str}")
        except Exception as exc:
            self._combo.blockSignals(False)
            self._table.setRowCount(0)
            self._table.setColumnCount(0)
            self._info_lbl.setText(f"Not a readable SQLite DB: {exc}")
            self.set_footer_summary(f"Database  ·  {size_str}")
