"""Theme palettes and Qt QSS stylesheets for ZeroClick."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QPalette


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg: str
    bg_elevated: str
    bg_header: str
    bg_hover: str
    bg_input: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    danger: str
    success: str
    warning: str
    scrollbar_thumb: str
    pygments_style: str


THEMES: dict[str, ThemePalette] = {
    "dark": ThemePalette(
        name="dark",
        bg="#141824",
        bg_elevated="#1c2233",
        bg_header="#10131d",
        bg_hover="#252d44",
        bg_input="#0e111a",
        border="#2b3550",
        text="#e8edf7",
        text_muted="#94a3b8",
        accent="#38bdf8",
        accent_hover="#7dd3fc",
        accent_soft="rgba(56, 189, 248, 0.16)",
        danger="#f87171",
        success="#34d399",
        warning="#fbbf24",
        scrollbar_thumb="#334155",
        pygments_style="monokai",
    ),
    "midnight": ThemePalette(
        name="midnight",
        bg="#0b0d14",
        bg_elevated="#121622",
        bg_header="#07080d",
        bg_hover="#1c2234",
        bg_input="#06070b",
        border="#20283d",
        text="#f1f5f9",
        text_muted="#7c8ca3",
        accent="#818cf8",
        accent_hover="#a5b4fc",
        accent_soft="rgba(129, 140, 248, 0.16)",
        danger="#fb7185",
        success="#4ade80",
        warning="#facc15",
        scrollbar_thumb="#29324b",
        pygments_style="native",
    ),
    "light": ThemePalette(
        name="light",
        bg="#f8fafc",
        bg_elevated="#ffffff",
        bg_header="#eef2f7",
        bg_hover="#e2e8f0",
        bg_input="#ffffff",
        border="#cbd5e1",
        text="#0f172a",
        text_muted="#475569",
        accent="#0284c7",
        accent_hover="#0369a1",
        accent_soft="rgba(2, 132, 199, 0.12)",
        danger="#dc2626",
        success="#059669",
        warning="#d97706",
        scrollbar_thumb="#94a3b8",
        pygments_style="friendly",
    ),
}


def get_palette(name: str) -> ThemePalette:
    return THEMES.get((name or "dark").lower(), THEMES["dark"])


def build_qt_palette(p: ThemePalette) -> QPalette:
    """Build a native QPalette so popups, combo dropdowns, and system widgets match the theme."""
    pal = QPalette()
    bg = QColor(p.bg)
    elev = QColor(p.bg_elevated)
    inp = QColor(p.bg_input)
    txt = QColor(p.text)
    muted = QColor(p.text_muted)
    acc = QColor(p.accent)
    pal.setColor(QPalette.ColorRole.Window, bg)
    pal.setColor(QPalette.ColorRole.WindowText, txt)
    pal.setColor(QPalette.ColorRole.Base, inp)
    pal.setColor(QPalette.ColorRole.AlternateBase, elev)
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(p.bg_header))
    pal.setColor(QPalette.ColorRole.ToolTipText, txt)
    pal.setColor(QPalette.ColorRole.Text, txt)
    pal.setColor(QPalette.ColorRole.Button, elev)
    pal.setColor(QPalette.ColorRole.ButtonText, txt)
    pal.setColor(QPalette.ColorRole.BrightText, acc)
    pal.setColor(QPalette.ColorRole.Link, acc)
    pal.setColor(QPalette.ColorRole.Highlight, acc)
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#081018" if p.name != "light" else "#ffffff"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, muted)
    return pal


def build_global_qss(p: ThemePalette) -> str:
    combo_sel_text = "#081018" if p.name != "light" else "#ffffff"
    return f"""
    QWidget {{
        color: {p.text};
        font-family: "Segoe UI", "Inter", sans-serif;
        font-size: 9.5pt;
    }}
    QToolTip {{
        background-color: {p.bg_header};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 4px 8px;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 9px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.accent};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 9px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.accent};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}
    QPushButton {{
        background-color: {p.bg_elevated};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 6px 12px;
    }}
    QPushButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.accent};
    }}
    QPushButton:pressed {{
        background-color: {p.accent_soft};
    }}
    QPushButton#primaryBtn {{
        background-color: {p.accent};
        color: {combo_sel_text};
        border: none;
        font-weight: 600;
    }}
    QPushButton#primaryBtn:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#headerIconBtn {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 3px 7px;
        font-size: 10pt;
        color: {p.text_muted};
    }}
    QPushButton#headerIconBtn:hover {{
        background-color: {p.bg_hover};
        color: {p.text};
        border-color: {p.border};
    }}
    QPushButton#headerIconBtn:checked {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border-color: {p.accent};
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
        background-color: {p.bg_input};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 5px 8px;
        selection-background-color: {p.accent};
        selection-color: #081018;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border-color: {p.accent};
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        border: none;
        width: 22px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_elevated};
        color: {p.text};
        border: 1px solid {p.border};
        outline: 0;
        padding: 3px;
        selection-background-color: {p.accent};
        selection-color: {combo_sel_text};
    }}
    QComboBox QAbstractItemView::item {{
        background-color: {p.bg_elevated};
        color: {p.text};
        padding: 6px 10px;
        min-height: 22px;
        border-radius: 4px;
    }}
    QComboBox QAbstractItemView::item:hover {{
        background-color: {p.bg_hover};
        color: {p.text};
    }}
    QComboBox QAbstractItemView::item:selected {{
        background-color: {p.accent};
        color: {combo_sel_text};
    }}
    QCheckBox {{
        spacing: 8px;
    }}
    QSlider::groove:horizontal {{
        background: {p.border};
        height: 5px;
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p.accent};
        height: 5px;
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p.accent_hover};
        border: 2px solid {p.bg_header};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QTableWidget, QTreeWidget, QListWidget {{
        background-color: {p.bg_input};
        alternate-background-color: {p.bg_elevated};
        border: 1px solid {p.border};
        border-radius: 7px;
        gridline-color: {p.border};
        selection-background-color: {p.accent_soft};
        selection-color: {p.text};
    }}
    QHeaderView::section {{
        background-color: {p.bg_header};
        color: {p.text_muted};
        border: none;
        border-bottom: 1px solid {p.border};
        border-right: 1px solid {p.border};
        padding: 5px 8px;
        font-weight: 600;
    }}
    QTabWidget::pane {{
        border: 1px solid {p.border};
        border-radius: 8px;
        background-color: {p.bg_elevated};
        top: -1px;
    }}
    QTabBar::tab {{
        background: {p.bg_header};
        color: {p.text_muted};
        border: 1px solid {p.border};
        border-bottom: none;
        border-top-left-radius: 7px;
        border-top-right-radius: 7px;
        padding: 7px 13px;
        margin-right: 3px;
    }}
    QTabBar::tab:selected {{
        background: {p.bg_elevated};
        color: {p.accent};
        font-weight: 600;
    }}
    QTabBar::tab:hover:!selected {{
        color: {p.text};
        background: {p.bg_hover};
    }}
    QGroupBox {{
        border: 1px solid {p.border};
        border-radius: 8px;
        margin-top: 10px;
        padding: 12px 10px 10px 10px;
        font-weight: 600;
        color: {p.accent};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 12px;
        padding: 0 5px;
    }}
    QMenu {{
        background-color: {p.bg_elevated};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 5px;
    }}
    QMenu::item {{
        padding: 7px 22px 7px 12px;
        border-radius: 5px;
    }}
    QMenu::item:selected {{
        background-color: {p.accent_soft};
        color: {p.accent};
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 4px 8px;
    }}
    """
