"""System tray icon and quick context menu for ZeroClick."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from zeroclick import APP_AUTHOR, APP_NAME, APP_VERSION
from zeroclick.utils import resource_path


class ZeroClickTray(QSystemTrayIcon):
    """Persistent Windows system tray controller for ZeroClick."""

    toggle_enabled_requested = Signal(bool)
    preview_file_requested = Signal()
    preview_folder_requested = Signal()
    open_settings_requested = Signal()
    open_about_requested = Signal()
    open_data_dir_requested = Signal()
    exit_requested = Signal()

    def __init__(self, enabled: bool, parent=None) -> None:
        ico_path = resource_path("assets/zeroclick.ico")
        icon = QIcon(str(ico_path)) if ico_path.exists() else QIcon()
        super().__init__(icon, parent)
        self.setToolTip(f"{APP_NAME} v{APP_VERSION} — Instant Hover Preview")

        self._menu = QMenu()
        header = QAction(f"{APP_NAME} v{APP_VERSION}  ·  by {APP_AUTHOR}", self._menu)
        header.setEnabled(False)
        self._menu.addAction(header)
        self._menu.addSeparator()

        self._enabled_action = QAction("Enable Hover Preview  (Ctrl+Alt+Z)", self._menu)
        self._enabled_action.setCheckable(True)
        self._enabled_action.setChecked(enabled)
        self._enabled_action.toggled.connect(self.toggle_enabled_requested.emit)
        self._menu.addAction(self._enabled_action)

        self._menu.addSeparator()

        prev_file = QAction("Preview a File...", self._menu)
        prev_file.triggered.connect(self.preview_file_requested.emit)
        self._menu.addAction(prev_file)

        prev_folder = QAction("Preview a Folder...", self._menu)
        prev_folder.triggered.connect(self.preview_folder_requested.emit)
        self._menu.addAction(prev_folder)

        self._menu.addSeparator()

        settings_act = QAction("Settings...", self._menu)
        settings_act.triggered.connect(self.open_settings_requested.emit)
        self._menu.addAction(settings_act)

        about_act = QAction("About ZeroClick...", self._menu)
        about_act.triggered.connect(self.open_about_requested.emit)
        self._menu.addAction(about_act)

        data_act = QAction("Open Config Folder", self._menu)
        data_act.triggered.connect(self.open_data_dir_requested.emit)
        self._menu.addAction(data_act)

        self._menu.addSeparator()

        exit_act = QAction("Exit ZeroClick", self._menu)
        exit_act.triggered.connect(self.exit_requested.emit)
        self._menu.addAction(exit_act)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.open_settings_requested.emit()

    def set_enabled_state(self, enabled: bool) -> None:
        self._enabled_action.blockSignals(True)
        self._enabled_action.setChecked(enabled)
        self._enabled_action.blockSignals(False)
        status = "Active" if enabled else "Paused"
        self.setToolTip(f"{APP_NAME} v{APP_VERSION} ({status})")
