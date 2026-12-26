"""Archive previewer (ZIP, WHL, JAR, APK, TAR, TGZ, TBZ2, TXZ, GZ, BZ2, XZ, 7Z)."""

from __future__ import annotations

import os
import tarfile
import zipfile

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

ARCHIVE_EXTENSIONS = {
    ".zip", ".whl", ".jar", ".apk", ".ipa", ".xpi", ".vsix", ".nupkg",
    ".war", ".ear", ".cbz", ".tar", ".tgz", ".tbz2", ".txz",
    ".gz", ".bz2", ".xz", ".7z",
}


class ArchivePreviewWidget(BasePreviewWidget):
    category_label = "Archive"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._entries: list[tuple[str, int, int, str]] = []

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

        self._summary_lbl = QLabel("Archive contents")
        self._summary_lbl.setStyleSheet(f"color: {palette.text_muted}; border: none; font-size: 8.5pt;")
        bl.addWidget(self._summary_lbl)

        self._filter_edit = QLineEdit()
        self._filter_edit.setPlaceholderText("Filter files...")
        self._filter_edit.setFixedWidth(180)
        self._filter_edit.textChanged.connect(self._apply_filter)
        bl.addWidget(self._filter_edit)
        layout.addWidget(bar)

        self._table = QTableWidget(self)
        self._table.setColumnCount(4)
        self._table.setHorizontalHeaderLabels(["Name", "Type", "Size", "Packed"])
        self._table.setAlternatingRowColors(True)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.verticalHeader().setVisible(False)
        self._table.setStyleSheet("border: none;")
        layout.addWidget(self._table, 1)

    def _apply_filter(self, query: str) -> None:
        q = query.strip().lower()
        filtered = [e for e in self._entries if not q or q in e[0].lower()]
        self._table.setRowCount(len(filtered))
        for r, (name, raw_sz, pack_sz, kind) in enumerate(filtered):
            self._table.setItem(r, 0, QTableWidgetItem(name))
            self._table.setItem(r, 1, QTableWidgetItem(kind))
            s_item = QTableWidgetItem("—" if kind == "Folder" else format_size(raw_sz))
            s_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            p_item = QTableWidgetItem("—" if kind == "Folder" or pack_sz < 0 else format_size(pack_sz))
            p_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._table.setItem(r, 2, s_item)
            self._table.setItem(r, 3, p_item)
        self._table.setColumnWidth(0, 340)
        self._table.setColumnWidth(1, 75)
        self._table.setColumnWidth(2, 85)
        self._table.setColumnWidth(3, 85)

    def _read_entries(self, path: str) -> tuple[list[tuple[str, int, int, str]], int, int]:
        low = path.lower()
        entries: list[tuple[str, int, int, str]] = []
        total_raw = 0
        max_entries = 1500

        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path, "r") as zf:
                infos = zf.infolist()
                for info in infos[:max_entries]:
                    kind = "Folder" if info.is_dir() else (os.path.splitext(info.filename)[1].upper().lstrip(".") or "File")
                    entries.append((info.filename, info.file_size, info.compress_size, kind))
                    total_raw += info.file_size
                return entries, len(infos), total_raw

        if low.endswith(".7z"):
            import py7zr
            with py7zr.SevenZipFile(path, mode="r") as sz:
                items = sz.list()
                for info in items[:max_entries]:
                    kind = "Folder" if info.is_directory else (os.path.splitext(info.filename)[1].upper().lstrip(".") or "File")
                    entries.append((info.filename, info.uncompressed, info.compressed or -1, kind))
                    total_raw += info.uncompressed
                return entries, len(items), total_raw

        if tarfile.is_tarfile(path):
            with tarfile.open(path, "r:*") as tf:
                members = tf.getmembers()
                for m in members[:max_entries]:
                    kind = "Folder" if m.isdir() else (os.path.splitext(m.name)[1].upper().lstrip(".") or "File")
                    entries.append((m.name, m.size, -1, kind))
                    total_raw += m.size
                return entries, len(members), total_raw

        # Single compressed stream (.gz, .bz2, .xz)
        base = os.path.splitext(os.path.basename(path))[0]
        sz = os.path.getsize(path) if os.path.exists(path) else 0
        return [(base, -1, sz, "Stream")], 1, sz

    def load_path(self, path: str) -> None:
        self._filter_edit.clear()
        arc_size = os.path.getsize(path) if os.path.exists(path) else 0
        ext = os.path.splitext(path)[1].upper().lstrip(".")
        try:
            self._entries, total_count, total_raw = self._read_entries(path)
        except Exception as exc:
            self._entries = [(f"Error reading archive: {exc}", 0, 0, "Error")]
            total_count, total_raw = 0, 0

        self._apply_filter("")
        ratio = ""
        if total_raw > 0 and arc_size > 0 and arc_size < total_raw:
            pct = (1.0 - (arc_size / total_raw)) * 100.0
            ratio = f"  ·  {pct:.0f}% saved"
        self._summary_lbl.setText(f"{total_count:,} items  ·  Unpacked: {format_size(total_raw)}")
        self.set_footer_summary(f"{ext} Archive  ·  {total_count:,} items  ·  {format_size(arc_size)}{ratio}")
