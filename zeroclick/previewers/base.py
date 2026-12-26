"""Base class and helpers for ZeroClick previewer widgets."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget

from zeroclick.ui.theme import ThemePalette


class BasePreviewWidget(QWidget):
    """Base widget implemented by every ZeroClick file/folder previewer."""

    # Optional signal emitted by interactive previewers (e.g. Folder viewer)
    # to ask the popup to preview a different path or update footer info.
    request_preview = Signal(str)
    status_changed = Signal(str)

    category_label: str = "File"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.palette = palette
        self._footer_summary: str = ""

    def load_path(self, path: str) -> None:
        """Load and display preview for the given file or folder path."""
        raise NotImplementedError

    def cleanup(self) -> None:
        """Stop playback, release file handles, and clear heavy buffers."""
        pass

    def footer_summary(self) -> str:
        return self._footer_summary

    def set_footer_summary(self, text: str) -> None:
        self._footer_summary = text
        self.status_changed.emit(text)
