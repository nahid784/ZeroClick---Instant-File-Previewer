"""Previewer dispatcher registry for ZeroClick.

Adding a new format previewer later is simple:
1. Subclass BasePreviewWidget in zeroclick/previewers/<your_module>.py
2. Register its extensions and category toggle here in create_preview_widget()
"""

from __future__ import annotations

import os

from zeroclick.previewers.archive import ARCHIVE_EXTENSIONS, ArchivePreviewWidget
from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.previewers.binary import BinaryPreviewWidget
from zeroclick.previewers.database import DATABASE_EXTENSIONS, DatabasePreviewWidget
from zeroclick.previewers.folder import FolderPreviewWidget
from zeroclick.previewers.font import FONT_EXTENSIONS, FontPreviewWidget
from zeroclick.previewers.image import IMAGE_EXTENSIONS, ImagePreviewWidget
from zeroclick.previewers.media import (
    AUDIO_EXTENSIONS,
    VIDEO_EXTENSIONS,
    AudioPreviewWidget,
    VideoPreviewWidget,
)
from zeroclick.previewers.office import OFFICE_EXTENSIONS, OfficePreviewWidget
from zeroclick.previewers.pdf import PDF_EXTENSIONS, PdfPreviewWidget
from zeroclick.previewers.text_code import (
    CODE_TEXT_EXTENSIONS,
    SPECIAL_FILENAMES,
    TextCodePreviewWidget,
)
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import is_probably_text


def resolve_category(path: str, custom_formats: dict[str, str] | None = None) -> str:
    """Classify any path into a ZeroClick preview category."""
    if os.path.isdir(path):
        return "folder"

    name = os.path.basename(path).lower()
    ext = os.path.splitext(name)[1].lower()

    # User-defined custom format mappings take priority
    if custom_formats and ext in custom_formats:
        mapped = str(custom_formats[ext]).strip().lower()
        if mapped in _CATEGORY_CLASS:
            return mapped

    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in AUDIO_EXTENSIONS:
        return "audio"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    if ext in PDF_EXTENSIONS:
        return "pdf"
    if ext in OFFICE_EXTENSIONS:
        return "office"
    if ext in ARCHIVE_EXTENSIONS:
        return "archive"
    if ext in FONT_EXTENSIONS:
        return "font"
    if ext in DATABASE_EXTENSIONS:
        return "database"
    if ext in CODE_TEXT_EXTENSIONS or name in SPECIAL_FILENAMES:
        return "text"
    if ext not in (".exe", ".dll", ".sys", ".pyd", ".ocx", ".scr", ".lnk", ".url", ".bin", ".iso", ".img"):
        if is_probably_text(path):
            return "text"
    return "binary"


_CATEGORY_SETTING_KEY = {
    "video": "preview_video",
    "audio": "preview_audio",
    "image": "preview_images",
    "pdf": "preview_pdf",
    "office": "preview_office",
    "text": "preview_code_text",
    "archive": "preview_archives",
    "folder": "preview_folders",
    "font": "preview_fonts",
    "database": "preview_databases",
    "binary": "preview_binary_fallback",
}

_CATEGORY_CLASS = {
    "video": VideoPreviewWidget,
    "audio": AudioPreviewWidget,
    "image": ImagePreviewWidget,
    "pdf": PdfPreviewWidget,
    "office": OfficePreviewWidget,
    "text": TextCodePreviewWidget,
    "archive": ArchivePreviewWidget,
    "folder": FolderPreviewWidget,
    "font": FontPreviewWidget,
    "database": DatabasePreviewWidget,
    "binary": BinaryPreviewWidget,
}


def is_category_enabled(category: str, settings: dict) -> bool:
    key = _CATEGORY_SETTING_KEY.get(category, "preview_binary_fallback")
    return bool(settings.get(key, True))


def create_preview_widget(
    path: str, settings: dict, palette: ThemePalette, parent=None
) -> tuple[BasePreviewWidget | None, str]:
    """Instantiate the appropriate previewer widget for `path`, or (None, category)."""
    custom = settings.get("custom_formats") if isinstance(settings.get("custom_formats"), dict) else None
    cat = resolve_category(path, custom_formats=custom)
    if not is_category_enabled(cat, settings):
        return None, cat
    cls = _CATEGORY_CLASS.get(cat, BinaryPreviewWidget)
    return cls(settings=settings, palette=palette, parent=parent), cat
