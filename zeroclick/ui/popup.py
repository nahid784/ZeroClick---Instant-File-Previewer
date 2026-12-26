"""Floating frameless hover-preview popup window for ZeroClick."""

from __future__ import annotations

import os

from PySide6.QtCore import QEasingCurve, QFileInfo, QPoint, QPropertyAnimation, QRect, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFileIconProvider,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizeGrip,
    QVBoxLayout,
    QWidget,
)

from zeroclick import APP_NAME
from zeroclick.previewers import create_preview_widget
from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette, get_palette
from zeroclick.utils import open_with_default_app, reveal_in_explorer


class PreviewPopup(QWidget):
    """Modern frameless floating popup that displays any file or folder preview."""

    closed_by_user = Signal()
    open_settings_requested = Signal()
    pin_toggled = Signal(bool)
    position_saved = Signal(int, int)

    def __init__(self, settings: dict) -> None:
        super().__init__(None)
        self.settings = settings
        self.palette: ThemePalette = get_palette(settings.get("theme", "dark"))
        self._icon_provider = QFileIconProvider()
        self._current_path: str = ""
        self._preview_widget: BasePreviewWidget | None = None
        self._pinned = False
        self._drag_offset: QPoint | None = None
        self._fade_anim: QPropertyAnimation | None = None

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self._apply_window_flags()

        # Root outer container with rounded border & dark background
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._card = QFrame(self)
        self._card.setObjectName("popupCard")
        card_layout = QVBoxLayout(self._card)
        card_layout.setContentsMargins(0, 0, 0, 0)
        card_layout.setSpacing(0)
        outer.addWidget(self._card)

        # Header Bar
        self._header = QWidget(self._card)
        self._header.setObjectName("popupHeader")
        self._header.setFixedHeight(40)
        hl = QHBoxLayout(self._header)
        hl.setContentsMargins(12, 4, 8, 4)
        hl.setSpacing(8)

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(20, 20)
        hl.addWidget(self._icon_lbl)

        self._title_lbl = QLabel(APP_NAME)
        self._title_lbl.setStyleSheet("font-weight: 700; font-size: 9.5pt;")
        hl.addWidget(self._title_lbl, 1)

        self._badge_lbl = QLabel("")
        self._badge_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(self._badge_lbl)

        self._pin_btn = QPushButton("📌")
        self._pin_btn.setObjectName("headerIconBtn")
        self._pin_btn.setCheckable(True)
        self._pin_btn.setToolTip("Pin popup (keep open & draggable)")
        self._pin_btn.toggled.connect(self._on_pin_toggled)
        hl.addWidget(self._pin_btn)

        self._open_btn = QPushButton("↗")
        self._open_btn.setObjectName("headerIconBtn")
        self._open_btn.setToolTip("Open with default application")
        self._open_btn.clicked.connect(self._open_current)
        hl.addWidget(self._open_btn)

        self._reveal_btn = QPushButton("📂")
        self._reveal_btn.setObjectName("headerIconBtn")
        self._reveal_btn.setToolTip("Show in File Explorer")
        self._reveal_btn.clicked.connect(self._reveal_current)
        hl.addWidget(self._reveal_btn)

        self._settings_btn = QPushButton("⚙")
        self._settings_btn.setObjectName("headerIconBtn")
        self._settings_btn.setToolTip("ZeroClick Settings")
        self._settings_btn.clicked.connect(self.open_settings_requested.emit)
        hl.addWidget(self._settings_btn)

        self._close_btn = QPushButton("✕")
        self._close_btn.setObjectName("headerIconBtn")
        self._close_btn.setToolTip("Close preview (Esc)")
        self._close_btn.clicked.connect(self._on_close_clicked)
        hl.addWidget(self._close_btn)

        card_layout.addWidget(self._header)

        # Preview Body Area
        self._body = QWidget(self._card)
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(0)
        card_layout.addWidget(self._body, 1)

        # Footer Bar
        self._footer = QWidget(self._card)
        self._footer.setObjectName("popupFooter")
        self._footer.setFixedHeight(28)
        fl = QHBoxLayout(self._footer)
        fl.setContentsMargins(12, 2, 4, 2)
        fl.setSpacing(6)

        self._footer_lbl = QLabel("")
        self._footer_lbl.setStyleSheet("font-size: 8.5pt;")
        fl.addWidget(self._footer_lbl, 1)

        self._grip = QSizeGrip(self._footer)
        self._grip.setFixedSize(16, 16)
        fl.addWidget(self._grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)

        card_layout.addWidget(self._footer)

        self._apply_theme_styles()
        self.resize(
            max(360, int(settings.get("popup_width", 680))),
            max(260, int(settings.get("popup_height", 500))),
        )

    def _apply_window_flags(self) -> None:
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        if self.settings.get("always_on_top", True):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def _apply_theme_styles(self) -> None:
        p = self.palette
        self._card.setStyleSheet(
            f"#popupCard {{ background-color: {p.bg}; border: 1px solid {p.border}; border-radius: 12px; }}"
        )
        self._header.setStyleSheet(
            f"#popupHeader {{ background-color: {p.bg_header}; border-bottom: 1px solid {p.border}; "
            f"border-top-left-radius: 11px; border-top-right-radius: 11px; }}"
        )
        self._footer.setStyleSheet(
            f"#popupFooter {{ background-color: {p.bg_header}; border-top: 1px solid {p.border}; "
            f"border-bottom-left-radius: 11px; border-bottom-right-radius: 11px; }}"
        )
        self._title_lbl.setStyleSheet(f"color: {p.text}; font-weight: 700; font-size: 9.5pt; border: none;")
        self._footer_lbl.setStyleSheet(f"color: {p.text_muted}; font-size: 8.5pt; border: none;")
        self._badge_lbl.setStyleSheet(
            f"background-color: {p.accent_soft}; color: {p.accent}; "
            f"border-radius: 5px; padding: 2px 7px; font-size: 7.5pt; font-weight: 700; border: none;"
        )
        self._header.setVisible(bool(self.settings.get("show_header", True)))
        self._footer.setVisible(bool(self.settings.get("show_footer", True)))

    def apply_settings(self, settings: dict) -> None:
        prev_top = self.settings.get("always_on_top", True)
        self.settings = settings
        self.palette = get_palette(settings.get("theme", "dark"))
        if prev_top != settings.get("always_on_top", True):
            was_vis = self.isVisible()
            self._apply_window_flags()
            if was_vis:
                self.show()
        self._apply_theme_styles()
        target_op = max(0.5, min(1.0, float(settings.get("popup_opacity", 0.97))))
        self.setWindowOpacity(target_op)
        if not self._pinned:
            self.resize(
                max(360, int(settings.get("popup_width", 680))),
                max(260, int(settings.get("popup_height", 500))),
            )

    @property
    def is_pinned(self) -> bool:
        return self._pinned

    @property
    def current_path(self) -> str:
        return self._current_path

    def _on_pin_toggled(self, checked: bool) -> None:
        self._pinned = checked
        self.pin_toggled.emit(checked)

    def _on_close_clicked(self) -> None:
        self._pin_btn.setChecked(False)
        self._pinned = False
        self.hide_popup()
        self.closed_by_user.emit()

    def _open_current(self) -> None:
        if self._current_path and os.path.exists(self._current_path):
            open_with_default_app(self._current_path)

    def _reveal_current(self) -> None:
        if self._current_path and os.path.exists(self._current_path):
            reveal_in_explorer(self._current_path)

    def _clear_preview(self) -> None:
        if self._preview_widget is not None:
            try:
                self._preview_widget.cleanup()
            except Exception:
                pass
            self._body_layout.removeWidget(self._preview_widget)
            self._preview_widget.deleteLater()
            self._preview_widget = None

    def show_preview(self, path: str, cursor_x: int, cursor_y: int, item_rect: tuple[int, int, int, int] = (0, 0, 0, 0)) -> bool:
        """Load and display the preview for `path`. Returns False if category disabled."""
        if not os.path.exists(path):
            return False

        widget, category = create_preview_widget(path, self.settings, self.palette, self._body)
        if widget is None:
            return False

        was_visible = self.isVisible()
        self._clear_preview()
        self._current_path = path
        self._preview_widget = widget
        widget.status_changed.connect(self._footer_lbl.setText)
        widget.request_preview.connect(lambda p: self.show_preview(p, cursor_x, cursor_y, item_rect))
        self._body_layout.addWidget(widget, 1)

        # Header metadata
        name = os.path.basename(path.rstrip("\\/")) or path
        self._title_lbl.setText(name)
        self._title_lbl.setToolTip(path)
        self._badge_lbl.setText(category.upper())
        self._icon_lbl.setPixmap(self._icon_provider.icon(QFileInfo(path)).pixmap(18, 18))
        self._footer_lbl.setText("Loading preview...")

        if not self._pinned:
            target_w = max(360, int(self.settings.get("popup_width", 680)))
            target_h = max(260, int(self.settings.get("popup_height", 500)))
            self.resize(target_w, target_h)

        # Position only when newly opening, or when unpinned and switching to another item
        if not was_visible or (not self._pinned and self.settings.get("position_mode", "smart") == "smart"):
            self._position_popup(cursor_x, cursor_y, item_rect)

        try:
            widget.load_path(path)
        except Exception as exc:
            self._footer_lbl.setText(f"Preview error: {exc}")

        target_op = max(0.5, min(1.0, float(self.settings.get("popup_opacity", 0.97))))
        if not was_visible:
            if self.settings.get("fade_animation", True):
                self.setWindowOpacity(0.0)
                self.show()
                if self._fade_anim is not None:
                    self._fade_anim.stop()
                self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
                self._fade_anim.setDuration(max(50, int(self.settings.get("fade_duration_ms", 140))))
                self._fade_anim.setStartValue(0.0)
                self._fade_anim.setEndValue(target_op)
                self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
                self._fade_anim.start()
            else:
                self.setWindowOpacity(target_op)
                self.show()
        else:
            self.setWindowOpacity(target_op)
        return True

    def _position_popup(self, cx: int, cy: int, item_rect: tuple[int, int, int, int]) -> None:
        if self._pinned and self.settings.get("remember_pinned_position", True):
            px = int(self.settings.get("pinned_x", -1))
            py = int(self.settings.get("pinned_y", -1))
            if px >= 0 and py >= 0:
                self.move(px, py)
                return

        screen = QGuiApplication.screenAt(QPoint(cx, cy)) or QGuiApplication.primaryScreen()
        geo: QRect = screen.availableGeometry() if screen else QRect(0, 0, 1920, 1080)
        w, h = self.width(), self.height()
        margin = 16
        mode = str(self.settings.get("position_mode", "smart")).lower()
        offset = int(self.settings.get("cursor_offset_px", 24))

        if mode == "top_right":
            x, y = geo.right() - w - margin, geo.top() + margin
        elif mode == "bottom_right":
            x, y = geo.right() - w - margin, geo.bottom() - h - margin
        elif mode == "center":
            x, y = geo.center().x() - w // 2, geo.center().y() - h // 2
        else:
            # Smart placement near cursor (avoid covering the hovered item!)
            anchor_right = item_rect[2] if item_rect[2] > item_rect[0] else cx
            anchor_left = item_rect[0] if item_rect[2] > item_rect[0] else cx
            if anchor_right + offset + w <= geo.right() - 8:
                x = anchor_right + offset
            elif anchor_left - offset - w >= geo.left() + 8:
                x = anchor_left - offset - w
            else:
                x = max(geo.left() + margin, min(geo.right() - w - margin, cx + offset))
            y = cy - h // 3
            y = max(geo.top() + margin, min(geo.bottom() - h - margin, y))

        x = max(geo.left() + 6, min(geo.right() - w - 6, x))
        y = max(geo.top() + 6, min(geo.bottom() - h - 6, y))
        self.move(x, y)

    def hide_popup(self) -> None:
        if self._fade_anim is not None:
            self._fade_anim.stop()
        self._clear_preview()
        self._current_path = ""
        self.hide()

    def contains_screen_point(self, x: int, y: int) -> bool:
        if not self.isVisible():
            return False
        return self.frameGeometry().contains(QPoint(x, y))

    def own_hwnd(self) -> int:
        try:
            return int(self.winId())
        except Exception:
            return 0

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._header.geometry().contains(event.pos()):
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            if self._pinned and self.settings.get("remember_pinned_position", True):
                p = self.pos()
                self.position_saved.emit(p.x(), p.y())
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self._on_close_clicked()
            return
        if event.key() == Qt.Key.Key_Space and hasattr(self._preview_widget, "toggle_play"):
            self._preview_widget.toggle_play()
            return
        super().keyPressEvent(event)
