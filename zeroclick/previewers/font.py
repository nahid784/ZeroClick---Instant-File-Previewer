"""Font specimen previewer (TTF, OTF, TTC)."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

FONT_EXTENSIONS = {".ttf", ".otf", ".ttc"}


class FontPreviewWidget(BasePreviewWidget):
    category_label = "Font"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._font_id = -1

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"border: none; background: {palette.bg_input};")

        self._container = QWidget()
        self._vbox = QVBoxLayout(self._container)
        self._vbox.setContentsMargins(20, 18, 20, 18)
        self._vbox.setSpacing(10)
        scroll.setWidget(self._container)
        outer.addWidget(scroll, 1)

    def _clear_labels(self) -> None:
        while self._vbox.count():
            item = self._vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def load_path(self, path: str) -> None:
        self.cleanup()
        self._clear_labels()
        size_str = format_size(os.path.getsize(path)) if os.path.exists(path) else ""
        ext = os.path.splitext(path)[1].upper().lstrip(".")

        self._font_id = QFontDatabase.addApplicationFont(path)
        families = QFontDatabase.applicationFontFamilies(self._font_id) if self._font_id != -1 else []
        if not families:
            lbl = QLabel("Could not load font preview.")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._vbox.addWidget(lbl)
            self.set_footer_summary(f"{ext} Font  ·  {size_str}")
            return

        family = families[0]
        title = QLabel(family)
        title.setStyleSheet(f"font-size: 26pt; font-family: '{family}'; color: {self.palette.accent};")
        self._vbox.addWidget(title)

        samples = [
            (11, "ABCDEFGHIJKLMNOPQRSTUVWXYZ  abcdefghijklmnopqrstuvwxyz"),
            (11, "0123456789  !@#$%^&*()_+-=[]{}|;':\",./<>?"),
            (12, "The quick brown fox jumps over the lazy dog."),
            (16, "The quick brown fox jumps over the lazy dog."),
            (22, "Instant Hover Preview with ZeroClick."),
            (32, "Aa Bb Cc 123"),
        ]
        for pt, text in samples:
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            f = QFont(family, pt)
            lbl.setFont(f)
            lbl.setStyleSheet(f"color: {self.palette.text};")
            self._vbox.addWidget(lbl)

        self._vbox.addStretch(1)
        self.set_footer_summary(f"{ext} Font  ·  {family}  ·  {size_str}")

    def cleanup(self) -> None:
        if self._font_id != -1:
            try:
                QFontDatabase.removeApplicationFont(self._font_id)
            except Exception:
                pass
            self._font_id = -1
