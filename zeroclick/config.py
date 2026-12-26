"""Persistent settings configuration for ZeroClick."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any, Callable

APP_DATA_DIR = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "ZeroClick"
SETTINGS_FILE = APP_DATA_DIR / "settings.json"
LOG_FILE = APP_DATA_DIR / "zeroclick.log"

DEFAULT_SETTINGS: dict[str, Any] = {
    # General
    "enabled": True,
    "start_with_windows": False,
    "show_tray_notifications": True,
    "ignore_fullscreen": True,
    "hotkey_toggle": "Ctrl+Alt+Z",
    "detect_desktop": True,
    "detect_explorer": True,
    "detect_file_dialogs": True,
    # Hover & Timing
    "hover_delay_ms": 400,           # Delay after hovering before popup appears
    "hide_delay_ms": 300,            # Grace delay after moving mouse away
    "auto_close_seconds": 0,         # 0 = never auto-close while hovering; >0 = max seconds
    "keep_open_on_popup_hover": True,# Allow moving mouse onto popup to interact/scroll
    "switch_instant_when_open": True,# Switch preview instantly when hovering another item while popup is open
    "require_modifier": "none",      # none | shift | ctrl | alt
    "poll_interval_ms": 60,          # Cursor check interval
    # Appearance & Layout
    "theme": "dark",                 # dark | midnight | light
    "popup_width": 680,
    "popup_height": 500,
    "popup_opacity": 0.97,           # 0.5 - 1.0
    "position_mode": "smart",        # smart | top_right | bottom_right | center
    "cursor_offset_px": 24,
    "fade_animation": True,
    "fade_duration_ms": 140,
    "show_header": True,
    "show_footer": True,
    "always_on_top": True,
    "remember_pinned_position": True,
    "pinned_x": -1,
    "pinned_y": -1,
    # Preview Categories
    "preview_video": True,
    "preview_audio": True,
    "preview_images": True,
    "preview_pdf": True,
    "preview_office": True,
    "preview_code_text": True,
    "preview_archives": True,
    "preview_folders": True,
    "preview_fonts": True,
    "preview_databases": True,
    "preview_binary_fallback": True,
    "custom_formats": {},            # e.g. {".myext": "text", ".vid2": "video"}
    # Media Player
    "video_autoplay": True,
    "video_muted": False,
    "video_loop": True,
    "media_volume": 75,              # 0 - 100
    "audio_autoplay": True,
    # Folders & Content Limits
    "folder_show_hidden": False,
    "folder_max_items": 500,
    "folder_compute_sizes": True,
    "max_text_preview_kb": 512,
    "max_hash_size_mb": 50,
    "code_font_size": 10,
    "code_word_wrap": False,
    "code_line_numbers": True,
    "markdown_render_html": True,
    "image_show_exif": True,
    "pdf_default_zoom": 100,
    # Exclusions
    "excluded_extensions": "",       # comma-separated, e.g. ".tmp, .part"
    "excluded_folders": "",          # semicolon or newline separated paths
}


class ConfigManager:
    """Thread-safe JSON config store with change listeners."""

    def __init__(self, path: Path = SETTINGS_FILE) -> None:
        self.path = path
        self._data: dict[str, Any] = copy.deepcopy(DEFAULT_SETTINGS)
        self._listeners: list[Callable[[dict[str, Any]], None]] = []
        self.load()

    def load(self) -> dict[str, Any]:
        self._data = copy.deepcopy(DEFAULT_SETTINGS)
        try:
            if self.path.exists():
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    for key, default_val in DEFAULT_SETTINGS.items():
                        if key in raw and isinstance(raw[key], (type(default_val), int, float)) if isinstance(default_val, float) else (key in raw and isinstance(raw[key], type(default_val))):
                            self._data[key] = raw[key]
        except Exception:
            # Keep defaults if settings file is corrupted
            pass
        return self._data

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:
            pass

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, DEFAULT_SETTINGS.get(key, default))

    def set(self, key: str, value: Any, save: bool = True, notify: bool = True) -> None:
        self._data[key] = value
        if save:
            self.save()
        if notify:
            self._emit()

    def update(self, values: dict[str, Any], save: bool = True, notify: bool = True) -> None:
        self._data.update(values)
        if save:
            self.save()
        if notify:
            self._emit()

    def reset_defaults(self) -> None:
        self._data = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()
        self._emit()

    def as_dict(self) -> dict[str, Any]:
        return copy.deepcopy(self._data)

    def add_listener(self, cb: Callable[[dict[str, Any]], None]) -> None:
        if cb not in self._listeners:
            self._listeners.append(cb)

    def _emit(self) -> None:
        snapshot = self.as_dict()
        for cb in list(self._listeners):
            try:
                cb(snapshot)
            except Exception:
                pass

    def get_excluded_extensions(self) -> set[str]:
        raw = str(self.get("excluded_extensions", "") or "")
        out: set[str] = set()
        for part in raw.replace(";", ",").replace(" ", ",").split(","):
            ext = part.strip().lower()
            if ext:
                if not ext.startswith("."):
                    ext = "." + ext
                out.add(ext)
        return out

    def get_custom_formats(self) -> dict[str, str]:
        raw = self.get("custom_formats", {})
        if not isinstance(raw, dict):
            return {}
        out: dict[str, str] = {}
        for k, v in raw.items():
            ext = str(k).strip().lower()
            cat = str(v).strip().lower()
            if ext and cat:
                if not ext.startswith("."):
                    ext = "." + ext
                out[ext] = cat
        return out

    def get_excluded_folders(self) -> list[str]:
        raw = str(self.get("excluded_folders", "") or "")
        out: list[str] = []
        for part in raw.replace(";", "\n").splitlines():
            p = part.strip()
            if p:
                out.append(os.path.normcase(os.path.normpath(p)))
        return out
