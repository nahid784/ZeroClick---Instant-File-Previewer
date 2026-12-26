"""PDF previewer powered by Qt6 Pdf (PySide6.QtPdf + QtPdfWidgets)."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

PDF_EXTENSIONS = {".pdf"}


class PdfPreviewWidget(BasePreviewWidget):
    category_label = "PDF"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._doc = QPdfDocument(self)
        self._file_size = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Compact PDF toolbar
        bar = QWidget()
        bar.setStyleSheet(
            f"background-color: {palette.bg_header}; border-bottom: 1px solid {palette.border};"
        )
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 5, 10, 5)
        bl.setSpacing(6)

        self._prev_btn = QPushButton("◀")
        self._prev_btn.setFixedWidth(30)
        self._prev_btn.clicked.connect(self._prev_page)
        bl.addWidget(self._prev_btn)

        self._page_lbl = QLabel("Page 0 / 0")
        self._page_lbl.setStyleSheet(f"color: {palette.text_muted}; border: none;")
        bl.addWidget(self._page_lbl)

        self._next_btn = QPushButton("▶")
        self._next_btn.setFixedWidth(30)
        self._next_btn.clicked.connect(self._next_page)
        bl.addWidget(self._next_btn)

        bl.addStretch(1)

        self._zoom_out_btn = QPushButton("−")
        self._zoom_out_btn.setFixedWidth(28)
        self._zoom_out_btn.clicked.connect(lambda: self._adjust_zoom(0.85))
        bl.addWidget(self._zoom_out_btn)

        self._fit_btn = QPushButton("Fit")
        self._fit_btn.clicked.connect(self._fit_width)
        bl.addWidget(self._fit_btn)

        self._zoom_in_btn = QPushButton("+")
        self._zoom_in_btn.setFixedWidth(28)
        self._zoom_in_btn.clicked.connect(lambda: self._adjust_zoom(1.18))
        bl.addWidget(self._zoom_in_btn)

        layout.addWidget(bar)

        self._view = QPdfView(self)
        self._view.setDocument(self._doc)
        self._view.setPageMode(QPdfView.PageMode.MultiPage)
        zoom_pct = int(settings.get("pdf_default_zoom", 100))
        if zoom_pct == 100:
            self._view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        else:
            self._view.setZoomMode(QPdfView.ZoomMode.Custom)
            self._view.setZoomFactor(max(0.25, min(4.0, zoom_pct / 100.0)))
        self._view.pageNavigator().currentPageChanged.connect(self._update_page_label)
        layout.addWidget(self._view, 1)

    def _update_page_label(self, *_args) -> None:
        total = self._doc.pageCount()
        cur = self._view.pageNavigator().currentPage() + 1 if total > 0 else 0
        self._page_lbl.setText(f"Page {cur} / {total}")

    def _prev_page(self) -> None:
        nav = self._view.pageNavigator()
        if nav.currentPage() > 0:
            nav.jump(nav.currentPage() - 1, nav.currentLocation())

    def _next_page(self) -> None:
        nav = self._view.pageNavigator()
        if nav.currentPage() + 1 < self._doc.pageCount():
            nav.jump(nav.currentPage() + 1, nav.currentLocation())

    def _fit_width(self) -> None:
        self._view.setZoomMode(QPdfView.ZoomMode.FitToWidth)

    def _adjust_zoom(self, factor: float) -> None:
        self._view.setZoomMode(QPdfView.ZoomMode.Custom)
        cur = max(0.2, self._view.zoomFactor())
        self._view.setZoomFactor(max(0.25, min(4.0, cur * factor)))

    def load_path(self, path: str) -> None:
        self._file_size = format_size(os.path.getsize(path)) if os.path.exists(path) else ""
        err = self._doc.load(path)
        if err != QPdfDocument.Error.None_:
            self._page_lbl.setText("Error loading PDF")
            self.set_footer_summary(f"PDF Error  ·  {self._file_size}")
            return
        self._update_page_label()
        self.set_footer_summary(f"PDF  ·  {self._doc.pageCount()} pages  ·  {self._file_size}")

    def cleanup(self) -> None:
        try:
            self._doc.close()
        except Exception:
            pass
