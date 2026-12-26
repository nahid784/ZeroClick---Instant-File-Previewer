"""Main ZeroClick application controller and hover state machine."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import sys
import time
from typing import Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from zeroclick import APP_NAME, APP_VERSION
from zeroclick.config import APP_DATA_DIR, ConfigManager
from zeroclick.explorer_hook import HoverTarget, HoverWatcherThread
from zeroclick.ui.popup import PreviewPopup
from zeroclick.ui.settings_window import SettingsWindow
from zeroclick.ui.theme import build_global_qss, build_qt_palette, get_palette
from zeroclick.ui.tray import ZeroClickTray
from zeroclick.utils import (
    is_fullscreen_foreground,
    is_modifier_pressed,
    is_mouse_button_down,
    resource_path,
)

_HOTKEY_ID = 0x5A43  # "ZC"
_MOD_ALT = 0x0001
_MOD_CONTROL = 0x0002
_MOD_NOREPEAT = 0x4000
_VK_Z = 0x5A
_WM_HOTKEY = 0x0312
_MUTEX_NAME = "Global\\ZeroClick_SingleInstance_Nahid784"


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, on_toggle) -> None:
        super().__init__()
        self._on_toggle = on_toggle

    def nativeEventFilter(self, event_type, message):
        if event_type == b"windows_generic_msg":
            try:
                msg = wt.MSG.from_address(int(message))
                if msg.message == _WM_HOTKEY and msg.wParam == _HOTKEY_ID:
                    self._on_toggle()
                    return True, 0
            except Exception:
                pass
        return False, 0


class ZeroClickController(QObject):
    """Coordinates hover detection thread, popup window, settings, tray, and hotkey."""

    _probe_signal = Signal(object, int, int)

    def __init__(self, app: QApplication) -> None:
        super().__init__()
        self.app = app
        self.config = ConfigManager()
        self.settings = self.config.as_dict()
        self.config.add_listener(self._on_settings_changed)

        self.app.setStyle("Fusion")
        pal = get_palette(self.settings.get("theme", "dark"))
        self.app.setPalette(build_qt_palette(pal))
        self.app.setStyleSheet(build_global_qss(pal))

        self.popup = PreviewPopup(self.settings)
        self.popup.open_settings_requested.connect(self.open_settings)
        self.popup.closed_by_user.connect(self._on_popup_closed_by_user)
        self.popup.position_saved.connect(self._on_pinned_pos_saved)

        self.settings_win = SettingsWindow(self.config)
        self.tray = ZeroClickTray(bool(self.settings.get("enabled", True)))
        self.tray.toggle_enabled_requested.connect(self.set_enabled)
        self.tray.preview_file_requested.connect(self._manual_preview_file)
        self.tray.preview_folder_requested.connect(self._manual_preview_folder)
        self.tray.open_settings_requested.connect(self.open_settings)
        self.tray.open_about_requested.connect(self.open_about)
        self.tray.open_data_dir_requested.connect(self._open_data_dir)
        self.tray.exit_requested.connect(self.quit)
        self.tray.show()

        # Hover state machine
        self._pending_path: Optional[str] = None
        self._pending_since: float = 0.0
        self._dismissed_path: Optional[str] = None
        self._leave_since: Optional[float] = None
        self._shown_at: float = 0.0

        self._probe_signal.connect(self._handle_probe)
        self._watcher = HoverWatcherThread(
            get_settings=lambda: self.settings,
            get_exclude_hwnds=self._get_exclude_hwnds,
            on_probe=lambda t, x, y: self._probe_signal.emit(t, x, y),
        )
        self._watcher.start()

        # Auto-close timer tick
        self._auto_close_timer = QTimer(self)
        self._auto_close_timer.setInterval(250)
        self._auto_close_timer.timeout.connect(self._check_auto_close)
        self._auto_close_timer.start()

        # Global hotkey Ctrl+Alt+Z
        self._hotkey_filter = _HotkeyFilter(self._toggle_enabled_hotkey)
        self.app.installNativeEventFilter(self._hotkey_filter)
        try:
            ctypes.windll.user32.RegisterHotKey(
                None, _HOTKEY_ID, _MOD_CONTROL | _MOD_ALT | _MOD_NOREPEAT, _VK_Z
            )
        except Exception:
            pass

        if self.settings.get("show_tray_notifications", True):
            self.tray.showMessage(
                f"{APP_NAME} is running",
                "Hover over any file or folder to preview it instantly. "
                "Right-click the tray icon for Settings & About. (Ctrl+Alt+Z toggles pause)",
                self.tray.MessageIcon.Information,
                4000,
            )

    def _get_exclude_hwnds(self) -> set[int]:
        hwnds: set[int] = set()
        for w in (self.popup, self.settings_win):
            try:
                if w.isVisible():
                    hwnds.add(int(w.winId()))
            except Exception:
                pass
        return hwnds

    def _is_excluded(self, path: str) -> bool:
        norm = os.path.normcase(os.path.normpath(path))
        for folder in self.config.get_excluded_folders():
            if norm == folder or norm.startswith(folder.rstrip("\\/") + os.sep):
                return True
        if os.path.isfile(path):
            ext = os.path.splitext(path)[1].lower()
            if ext and ext in self.config.get_excluded_extensions():
                return True
        return False

    def _on_settings_changed(self, snapshot: dict) -> None:
        self.settings = snapshot
        p = get_palette(snapshot.get("theme", "dark"))
        self.app.setPalette(build_qt_palette(p))
        self.app.setStyleSheet(build_global_qss(p))
        self.popup.apply_settings(snapshot)
        self.tray.set_enabled_state(bool(snapshot.get("enabled", True)))

    def _on_pinned_pos_saved(self, x: int, y: int) -> None:
        self.config.update({"pinned_x": x, "pinned_y": y}, save=True, notify=False)
        self.settings = self.config.as_dict()

    def _on_popup_closed_by_user(self) -> None:
        self._dismissed_path = self._pending_path
        self._leave_since = None

    def _toggle_enabled_hotkey(self) -> None:
        self.set_enabled(not bool(self.settings.get("enabled", True)))

    def set_enabled(self, enabled: bool) -> None:
        self.config.set("enabled", enabled)
        if not enabled and not self.popup.is_pinned:
            self.popup.hide_popup()
        if self.settings.get("show_tray_notifications", True):
            self.tray.showMessage(
                APP_NAME,
                "Hover preview ENABLED" if enabled else "Hover preview PAUSED",
                self.tray.MessageIcon.Information,
                1800,
            )

    def _handle_probe(self, target: Optional[HoverTarget], cx: int, cy: int) -> None:
        now = time.monotonic()

        # If popup is pinned, leave it open; still update if hovering another item? No, keep pinned item stable.
        if self.popup.is_pinned:
            return

        if not self.settings.get("enabled", True):
            if self.popup.isVisible():
                self.popup.hide_popup()
            return

        # Keep open while cursor is directly over the popup so user can interact
        if (
            self.settings.get("keep_open_on_popup_hover", True)
            and self.popup.isVisible()
            and self.popup.contains_screen_point(cx, cy)
        ):
            self._leave_since = None
            return

        # Don't interrupt dragging/clicking or fullscreen apps/games
        if is_mouse_button_down():
            self._pending_since = now
            return
        if self.settings.get("ignore_fullscreen", True) and is_fullscreen_foreground(self._get_exclude_hwnds()):
            if self.popup.isVisible():
                self.popup.hide_popup()
            return

        # Check required modifier key
        if not is_modifier_pressed(str(self.settings.get("require_modifier", "none"))):
            target = None

        # Filter excluded files/folders
        if target is not None and self._is_excluded(target.path):
            target = None

        if target is None:
            self._pending_path = None
            self._dismissed_path = None
            if self.popup.isVisible():
                hide_delay = max(0, int(self.settings.get("hide_delay_ms", 300))) / 1000.0
                if self._leave_since is None:
                    self._leave_since = now
                elif (now - self._leave_since) >= hide_delay:
                    self.popup.hide_popup()
                    self._leave_since = None
            return

        # Cursor is hovering a valid file or folder
        self._leave_since = None
        if target.path == self._dismissed_path:
            return

        if target.path == self.popup.current_path and self.popup.isVisible():
            return

        if target.path != self._pending_path:
            self._pending_path = target.path
            self._pending_since = now

        hover_delay = max(0, int(self.settings.get("hover_delay_ms", 400))) / 1000.0
        if self.popup.isVisible() and self.settings.get("switch_instant_when_open", True):
            hover_delay = min(hover_delay, 0.08)

        if (now - self._pending_since) >= hover_delay:
            shown = self.popup.show_preview(target.path, target.cursor_x, target.cursor_y, target.item_rect)
            if shown:
                self._shown_at = now

    def _check_auto_close(self) -> None:
        max_sec = int(self.settings.get("auto_close_seconds", 0))
        if max_sec > 0 and self.popup.isVisible() and not self.popup.is_pinned:
            if (time.monotonic() - self._shown_at) >= max_sec:
                self._dismissed_path = self.popup.current_path
                self.popup.hide_popup()

    def _manual_preview_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(None, f"{APP_NAME} — Preview File", os.path.expanduser("~"))
        if path:
            self.popup.show_preview(path, 240, 200)

    def _manual_preview_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(None, f"{APP_NAME} — Preview Folder", os.path.expanduser("~"))
        if path:
            self.popup.show_preview(path, 240, 200)

    def open_settings(self) -> None:
        self.settings_win.show_settings_tab()

    def open_about(self) -> None:
        self.settings_win.show_about_tab()

    def _open_data_dir(self) -> None:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(APP_DATA_DIR))
        except Exception:
            pass

    def quit(self) -> None:
        self._auto_close_timer.stop()
        self._watcher.stop()
        self._watcher.join(timeout=1.0)
        try:
            ctypes.windll.user32.UnregisterHotKey(None, _HOTKEY_ID)
        except Exception:
            pass
        self.popup.hide_popup()
        self.tray.hide()
        self.app.quit()


def _acquire_single_instance_mutex():
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return None
        return handle
    except Exception:
        return True


def run_app() -> int:
    # Ensure crisp high-DPI scaling on modern Windows displays
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)

    ico_path = resource_path("assets/zeroclick.ico")
    if ico_path.exists():
        app.setWindowIcon(QIcon(str(ico_path)))

    mutex = _acquire_single_instance_mutex()
    if mutex is None:
        QMessageBox.information(
            None,
            APP_NAME,
            f"{APP_NAME} is already running in the system tray.",
        )
        return 0

    controller = ZeroClickController(app)
    app.aboutToQuit.connect(lambda: controller.popup.hide_popup())
    return app.exec()
