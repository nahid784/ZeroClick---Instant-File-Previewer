"""Interactive Folder contents previewer for ZeroClick."""

from __future__ import annotations

import os

from PySide6.QtCore import QFileInfo, Qt
from PySide6.QtWidgets import (
    QFileIconProvider,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size, format_timestamp, is_hidden_path, open_with_default_app


class FolderPreviewWidget(BasePreviewWidget):
    category_label = "Folder"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._icon_provider = QFileIconProvider()
        self._current_dir = ""
        self._history: list[str] = []
        self._entries: list[tuple[str, str, bool, int, float, str]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QWidget()
        bar.setStyleSheet(
            f"background-color: {palette.bg_header}; border-bottom: 1px solid {palette.border};"
        )
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 6, 10, 6)
        bl.setSpacing(6)

        self._back_btn = QPushButton("←")
        self._back_btn.setFixedWidth(30)
        self._back_btn.setToolTip("Go back to previous folder")
        self._back_btn.setEnabled(False)
        self._back_btn.clicked.connect(self._go_back)
        bl.addWidget(self._back_btn)

        self._up_btn = QPushButton("↑")
        self._up_btn.setFixedWidth(30)
        self._up_btn.setToolTip("Open parent folder")
        self._up_btn.clicked.connect(self._go_up)
        bl.addWidget(self._up_btn)

        self._stats_lbl = QLabel("")
        self._stats_lbl.setStyleSheet(f"color: {palette.text_muted}; border: none; font-size: 8.5pt;")
        bl.addWidget(self._stats_lbl, 1)

        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText("Search inside folder...")
        self._filter_edit.setFixedWidth(185)
        self._filter_edit.textChanged.connect(self._apply_filter)
        bl.addWidget(self._filter_edit)
        layout.addWidget(bar)

        self._table = QTableWidget(self)
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["Name", "Type", "Size", "Modified"])
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.verticalHeader().setVisible(False)
        self._table.setStyleSheet("border: none;")
        self._table.cellDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self._table, 1)

        hint = QLabel("Tip: Double-click a subfolder to browse inside, or a file to open it.")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setStyleSheet(
            f"background-color: {palette.bg_header}; color: {palette.text_muted}; "
            f"font-size: 8pt; padding: 4px; border-top: 1px solid {palette.border};"
        )
        layout.addWidget(hint)

    def _go_back(self) -> None:
        if self._history:
            prev = self._history.pop()
            self._back_btn.setEnabled(bool(self._history))
            self._load_dir(prev, push_history=False)

    def _go_up(self) -> None:
        if not self._current_dir:
            return
        parent = os.path.dirname(self._current_dir.rstrip("\\/"))
        if parent and parent != self._current_dir and os.path.isdir(parent):
            self._load_dir(parent, push_history=True)

    def _on_double_click(self, row: int, _col: int) -> None:
        name_item = self._table.item(row, 0)
        if not name_item:
            return
        full_path = name_item.data(Qt.ItemDataRole.UserRole)
        if not full_path:
            return
        if os.path.isdir(full_path):
            self._load_dir(full_path, push_history=True)
        else:
            open_with_default_app(full_path)

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        filtered = [e for e in self._entries if not q or q in e[0].lower()]
        self._table.setRowCount(len(filtered))
        for r, (name, full_path, is_dir, size, mtime, kind) in enumerate(filtered):
            icon = self._icon_provider.icon(QFileInfo(full_path))
            name_item = QTableWidgetItem(icon, name)
            name_item.setData(Qt.ItemDataRole.UserRole, full_path)
            self._table.setItem(r, 0, name_item)
            self._table.setItem(r, 1, QTableWidgetItem(kind))
            sz_item = QTableWidgetItem("—" if is_dir else format_size(size))
            sz_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._table.setItem(r, 2, sz_item)
            self._table.setItem(r, 3, QTableWidgetItem(format_timestamp(mtime)[:16] if mtime else "—"))

        self._table.setColumnWidth(0, 290)
        self._table.setColumnWidth(1, 80)
        self._table.setColumnWidth(2, 82)
        self._table.setColumnWidth(3, 125)

    def _load_dir(self, path: str, push_history: bool = False) -> None:
        if push_history and self._current_dir and self._current_dir != path:
            self._history.append(self._current_dir)
            self._back_btn.setEnabled(True)
        self._current_dir = path
        self._filter_edit.clear()

        show_hidden = bool(self.settings.get("folder_show_hidden", False))
        max_items = max(50, int(self.settings.get("folder_max_items", 500)))
        compute_sizes = bool(self.settings.get("folder_compute_sizes", True))

        entries: list[tuple[str, str, bool, int, float, str]] = []
        folder_count = 0
        file_count = 0
        total_file_bytes = 0
        truncated = False

        try:
            with os.scandir(path) as it:
                for de in it:
                    if not show_hidden and is_hidden_path(de.path):
                        continue
                    try:
                        is_dir = de.is_dir(follow_symlinks=False)
                        st = de.stat(follow_symlinks=False)
                        sz = 0 if is_dir else st.st_size
                        mtime = st.st_mtime
                    except Exception:
                        is_dir = False
                        sz = 0
                        mtime = 0.0

                    if is_dir:
                        folder_count += 1
                        kind = "Folder"
                    else:
                        file_count += 1
                        if compute_sizes:
                            total_file_bytes += sz
                        kind = os.path.splitext(de.name)[1].upper().lstrip(".") or "File"

                    if len(entries) < max_items:
                        entries.append((de.name, de.path, is_dir, sz, mtime, kind))
                    else:
                        truncated = True
        except PermissionError:
            self._entries = []
            self._table.setRowCount(0)
            self._stats_lbl.setText("Access denied")
            self.set_footer_summary("Folder  ·  Access denied")
            return
        except Exception as exc:
            self._entries = []
            self._table.setRowCount(0)
            self._stats_lbl.setText(f"Error: {exc}")
            self.set_footer_summary("Folder  ·  Error reading directory")
            return

        # Sort folders first, then files alphabetically
        entries.sort(key=lambda e: (0 if e[2] else 1, e[0].lower()))
        self._entries = entries
        self._apply_filter("")

        parts = [f"{folder_count} folder{'s' if folder_count != 1 else ''}",
                 f"{file_count} file{'s' if file_count != 1 else ''}"]
        if compute_sizes and file_count > 0:
            parts.append(format_size(total_file_bytes))
        if truncated:
            parts.append(f"showing first {max_items}")
        summary = "  ·  ".join(parts)
        self._stats_lbl.setText(summary)
        self.set_footer_summary(f"Folder  ·  {summary}")

    def load_path(self, path: str) -> None:
        self._history.clear()
        self._back_btn.setEnabled(False)
        self._load_dir(path, push_history=False)
