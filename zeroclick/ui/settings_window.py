"""Tabbed Settings & About window for ZeroClick."""

from __future__ import annotations

import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListView,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from zeroclick import (
    APP_AUTHOR,
    APP_DESCRIPTION,
    APP_GITHUB_URL,
    APP_LINKEDIN_URL,
    APP_NAME,
    APP_VERSION,
)
from zeroclick.config import APP_DATA_DIR, ConfigManager
from zeroclick.ui.theme import build_global_qss, build_qt_palette, get_palette
from zeroclick.utils import is_startup_enabled, resource_path, set_startup_enabled

CUSTOM_FORMAT_CATEGORIES: list[tuple[str, str]] = [
    ("text", "Text / Code"),
    ("video", "Video"),
    ("audio", "Audio"),
    ("image", "Image"),
    ("pdf", "PDF Document"),
    ("office", "Office / Document"),
    ("archive", "Archive"),
    ("font", "Font"),
    ("database", "Database (SQLite)"),
    ("binary", "Binary / Hex Inspector"),
]
_CATEGORY_LABELS = dict(CUSTOM_FORMAT_CATEGORIES)


def _make_scroll_page() -> tuple[QScrollArea, QVBoxLayout]:
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setStyleSheet("QScrollArea { border: none; background: transparent; }")
    inner = QWidget()
    inner.setObjectName("scrollPageInner")
    inner.setStyleSheet("#scrollPageInner { background: transparent; }")
    layout = QVBoxLayout(inner)
    layout.setContentsMargins(14, 14, 14, 14)
    layout.setSpacing(12)
    area.setWidget(inner)
    return area, layout


class SettingsWindow(QDialog):
    """Complete Settings + About dialog for ZeroClick."""

    def __init__(self, config: ConfigManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self._combos: list[QComboBox] = []
        self._custom_formats: dict[str, str] = {}

        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.resize(740, 650)
        self.setMinimumSize(660, 560)

        ico_path = resource_path("assets/zeroclick.ico")
        if ico_path.exists():
            self.setWindowIcon(QIcon(str(ico_path)))

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(12)

        # Header banner
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        png_path = resource_path("assets/zeroclick.png")
        if png_path.exists():
            logo = QLabel()
            logo.setPixmap(
                QPixmap(str(png_path)).scaled(
                    40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
            hdr.addWidget(logo)
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        t_lbl = QLabel(f"{APP_NAME} Preferences")
        t_lbl.setStyleSheet("font-size: 14pt; font-weight: 700;")
        self._sub_lbl = QLabel(f"Instant Hover File & Folder Previewer  ·  v{APP_VERSION}")
        title_col.addWidget(t_lbl)
        title_col.addWidget(self._sub_lbl)
        hdr.addLayout(title_col, 1)
        root.addLayout(hdr)

        # Tabs (note: use && so Qt renders a literal '&' instead of a mnemonic shortcut)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_general_tab(), "General")
        self.tabs.addTab(self._build_hover_tab(), "Hover && Timing")
        self.tabs.addTab(self._build_appearance_tab(), "Appearance")
        self.tabs.addTab(self._build_formats_tab(), "Formats")
        self.tabs.addTab(self._build_media_tab(), "Media && Content")
        self.tabs.addTab(self._build_exclusions_tab(), "Exclusions")
        self.tabs.addTab(self._build_about_tab(), "About")
        root.addWidget(self.tabs, 1)

        # Bottom action buttons
        btn_bar = QHBoxLayout()
        self._reset_btn = QPushButton("Reset Defaults")
        self._reset_btn.clicked.connect(self._on_reset)
        btn_bar.addWidget(self._reset_btn)
        btn_bar.addStretch(1)

        self._cancel_btn = QPushButton("Cancel")
        self._cancel_btn.clicked.connect(self.reject)
        btn_bar.addWidget(self._cancel_btn)

        self._apply_btn = QPushButton("Apply")
        self._apply_btn.clicked.connect(self._save_values)
        btn_bar.addWidget(self._apply_btn)

        self._save_btn = QPushButton("Save && Close")
        self._save_btn.setObjectName("primaryBtn")
        self._save_btn.clicked.connect(self._save_and_close)
        btn_bar.addWidget(self._save_btn)
        root.addLayout(btn_bar)

        self._load_values()
        self._apply_theme(str(config.get("theme", "dark")))

    def _make_combo(self) -> QComboBox:
        """Create a QComboBox with a dedicated QListView so popup theming always works."""
        cb = QComboBox()
        lv = QListView()
        cb.setView(lv)
        self._combos.append(cb)
        return cb

    def _apply_theme(self, theme_name: str) -> None:
        p = get_palette(theme_name)
        qt_pal = build_qt_palette(p)
        sel_txt = "#081018" if p.name != "light" else "#ffffff"

        self.setPalette(qt_pal)
        self.setStyleSheet(
            f"QDialog {{ background-color: {p.bg}; color: {p.text}; }}" + build_global_qss(p)
        )

        # Ensure every QComboBox popup list view explicitly uses the active palette & colors
        popup_qss = (
            f"QListView {{"
            f"  background-color: {p.bg_elevated};"
            f"  color: {p.text};"
            f"  border: 1px solid {p.border};"
            f"  outline: 0;"
            f"  padding: 3px;"
            f"}}"
            f"QListView::item {{"
            f"  background-color: {p.bg_elevated};"
            f"  color: {p.text};"
            f"  padding: 6px 10px;"
            f"  border-radius: 4px;"
            f"}}"
            f"QListView::item:hover {{"
            f"  background-color: {p.bg_hover};"
            f"  color: {p.text};"
            f"}}"
            f"QListView::item:selected {{"
            f"  background-color: {p.accent};"
            f"  color: {sel_txt};"
            f"}}"
        )
        for cb in self._combos:
            cb.setPalette(qt_pal)
            view = cb.view()
            if view is not None:
                view.setPalette(qt_pal)
                view.setStyleSheet(popup_qss)
                parent_container = view.parentWidget()
                if parent_container is not None:
                    parent_container.setPalette(qt_pal)
                    parent_container.setStyleSheet(
                        f"background-color: {p.bg_elevated}; border: 1px solid {p.border};"
                    )

        # Update dynamic inline-styled header & About card widgets
        self._sub_lbl.setStyleSheet(f"font-size: 8.8pt; color: {p.text_muted};")
        self._about_card.setStyleSheet(
            f"#aboutCard {{"
            f"  background-color: {p.bg_elevated};"
            f"  border: 1px solid {p.border};"
            f"  border-radius: 12px;"
            f"}}"
        )
        self._about_name_lbl.setStyleSheet(
            f"font-size: 20pt; font-weight: 800; color: {p.accent}; border: none; background: transparent;"
        )
        self._about_ver_lbl.setStyleSheet(
            f"color: {p.text_muted}; font-size: 9.5pt; border: none; background: transparent;"
        )
        self._about_desc_lbl.setStyleSheet(
            f"color: {p.text}; font-size: 9.5pt; border: none; background: transparent;"
        )
        self._about_author_lbl.setStyleSheet(
            f"color: {p.text}; font-size: 11pt; border: none; background: transparent;"
        )
        self._about_raw_links.setStyleSheet("border: none; background: transparent;")
        self._about_raw_links.setText(
            f"<div style='text-align:center; color:{p.text_muted}; font-size:8.5pt; margin-top:4px;'>"
            f"GitHub: <a href='{APP_GITHUB_URL}' style='color:{p.accent};'>{APP_GITHUB_URL}</a><br>"
            f"LinkedIn: <a href='{APP_LINKEDIN_URL}' style='color:{p.accent};'>{APP_LINKEDIN_URL}</a>"
            f"</div>"
        )
        self._gh_btn.setStyleSheet(
            f"QPushButton {{ background-color: {p.accent}; color: {sel_txt}; border: none; "
            f"border-radius: 7px; padding: 7px 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {p.accent_hover}; }}"
        )
        self._li_btn.setStyleSheet(
            f"QPushButton {{ background-color: {p.bg_header}; color: {p.text}; border: 1px solid {p.border}; "
            f"border-radius: 7px; padding: 7px 14px; font-weight: 600; }}"
            f"QPushButton:hover {{ background-color: {p.bg_hover}; border-color: {p.accent}; }}"
        )

    def _build_general_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        grp1 = QGroupBox("Application")
        v1 = QVBoxLayout(grp1)
        self.chk_enabled = QCheckBox("Enable hover preview (Hotkey: Ctrl + Alt + Z to toggle)")
        self.chk_startup = QCheckBox("Start ZeroClick automatically when Windows starts")
        self.chk_tray_notif = QCheckBox("Show system tray notifications")
        self.chk_ignore_fs = QCheckBox("Pause automatically when a fullscreen app or game is active")
        for w in (self.chk_enabled, self.chk_startup, self.chk_tray_notif, self.chk_ignore_fs):
            v1.addWidget(w)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Hover Detection Locations")
        v2 = QVBoxLayout(grp2)
        self.chk_det_desktop = QCheckBox("Windows Desktop icons")
        self.chk_det_explorer = QCheckBox("File Explorer windows (Icons, List, Details, Tiles)")
        self.chk_det_dialogs = QCheckBox("File Open / Save dialogs (best effort)")
        for w in (self.chk_det_desktop, self.chk_det_explorer, self.chk_det_dialogs):
            v2.addWidget(w)
        layout.addWidget(grp2)

        grp3 = QGroupBox("Keyboard Shortcuts")
        f3 = QFormLayout(grp3)
        f3.addRow("Toggle Enable / Pause:", QLabel("<b>Ctrl + Alt + Z</b>"))
        f3.addRow("Close active popup:", QLabel("<b>Esc</b>"))
        f3.addRow("Play / Pause media:", QLabel("<b>Space</b> (when popup is focused)"))
        layout.addWidget(grp3)

        layout.addStretch(1)
        return area

    def _build_hover_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        grp1 = QGroupBox("Popup Timing && Duration")
        f1 = QFormLayout(grp1)
        f1.setSpacing(10)

        delay_row = QHBoxLayout()
        self.slider_hover_delay = QSlider(Qt.Orientation.Horizontal)
        self.slider_hover_delay.setRange(0, 3000)
        self.slider_hover_delay.setSingleStep(50)
        self.spin_hover_delay = QSpinBox()
        self.spin_hover_delay.setRange(0, 3000)
        self.spin_hover_delay.setSingleStep(50)
        self.spin_hover_delay.setSuffix(" ms")
        self.slider_hover_delay.valueChanged.connect(self.spin_hover_delay.setValue)
        self.spin_hover_delay.valueChanged.connect(self.slider_hover_delay.setValue)
        delay_row.addWidget(self.slider_hover_delay, 1)
        delay_row.addWidget(self.spin_hover_delay)
        f1.addRow("Hover delay before popup opens:", delay_row)

        hide_row = QHBoxLayout()
        self.slider_hide_delay = QSlider(Qt.Orientation.Horizontal)
        self.slider_hide_delay.setRange(0, 2500)
        self.slider_hide_delay.setSingleStep(50)
        self.spin_hide_delay = QSpinBox()
        self.spin_hide_delay.setRange(0, 2500)
        self.spin_hide_delay.setSingleStep(50)
        self.spin_hide_delay.setSuffix(" ms")
        self.slider_hide_delay.valueChanged.connect(self.spin_hide_delay.setValue)
        self.spin_hide_delay.valueChanged.connect(self.slider_hide_delay.setValue)
        hide_row.addWidget(self.slider_hide_delay, 1)
        hide_row.addWidget(self.spin_hide_delay)
        f1.addRow("Grace delay before hiding:", hide_row)

        self.spin_auto_close = QSpinBox()
        self.spin_auto_close.setRange(0, 600)
        self.spin_auto_close.setSuffix(" sec  (0 = stay open while hovering)")
        f1.addRow("Auto-close popup after:", self.spin_auto_close)

        self.spin_poll_ms = QSpinBox()
        self.spin_poll_ms.setRange(30, 300)
        self.spin_poll_ms.setSingleStep(10)
        self.spin_poll_ms.setSuffix(" ms (lower = faster response)")
        f1.addRow("Hover detection interval:", self.spin_poll_ms)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Hover Behavior")
        v2 = QVBoxLayout(grp2)
        self.chk_keep_popup_hover = QCheckBox(
            "Keep popup open when I move my mouse onto it (recommended for video/PDF/folders)"
        )
        self.chk_switch_instant = QCheckBox(
            "Switch preview instantly when hovering another file while popup is already open"
        )
        v2.addWidget(self.chk_keep_popup_hover)
        v2.addWidget(self.chk_switch_instant)

        mod_row = QHBoxLayout()
        mod_row.addWidget(QLabel("Require modifier key while hovering:"))
        self.cmb_modifier = self._make_combo()
        self.cmb_modifier.addItem("None (pure ZeroClick hover)", "none")
        self.cmb_modifier.addItem("Hold Shift", "shift")
        self.cmb_modifier.addItem("Hold Ctrl", "ctrl")
        self.cmb_modifier.addItem("Hold Alt", "alt")
        mod_row.addWidget(self.cmb_modifier, 1)
        v2.addLayout(mod_row)
        layout.addWidget(grp2)

        layout.addStretch(1)
        return area

    def _build_appearance_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        grp1 = QGroupBox("Theme && Window")
        f1 = QFormLayout(grp1)
        f1.setSpacing(10)

        self.cmb_theme = self._make_combo()
        self.cmb_theme.addItem("Dark (Slate & Cyan)", "dark")
        self.cmb_theme.addItem("Midnight (Deep OLED & Indigo)", "midnight")
        self.cmb_theme.addItem("Light (Clean Crisp)", "light")
        self.cmb_theme.currentIndexChanged.connect(self._on_theme_combo_changed)
        f1.addRow("Color theme:", self.cmb_theme)

        self.spin_width = QSpinBox()
        self.spin_width.setRange(360, 1600)
        self.spin_width.setSingleStep(20)
        self.spin_width.setSuffix(" px")
        f1.addRow("Popup width:", self.spin_width)

        self.spin_height = QSpinBox()
        self.spin_height.setRange(260, 1200)
        self.spin_height.setSingleStep(20)
        self.spin_height.setSuffix(" px")
        f1.addRow("Popup height:", self.spin_height)

        op_row = QHBoxLayout()
        self.slider_opacity = QSlider(Qt.Orientation.Horizontal)
        self.slider_opacity.setRange(55, 100)
        self.lbl_opacity = QLabel("97%")
        self.lbl_opacity.setFixedWidth(40)
        self.slider_opacity.valueChanged.connect(lambda v: self.lbl_opacity.setText(f"{v}%"))
        op_row.addWidget(self.slider_opacity, 1)
        op_row.addWidget(self.lbl_opacity)
        f1.addRow("Popup opacity:", op_row)

        self.cmb_pos = self._make_combo()
        self.cmb_pos.addItem("Smart (next to hovered item)", "smart")
        self.cmb_pos.addItem("Top-right corner of screen", "top_right")
        self.cmb_pos.addItem("Bottom-right corner of screen", "bottom_right")
        self.cmb_pos.addItem("Center of screen", "center")
        f1.addRow("Popup position:", self.cmb_pos)

        self.spin_offset = QSpinBox()
        self.spin_offset.setRange(4, 120)
        self.spin_offset.setSuffix(" px")
        f1.addRow("Offset from hovered item:", self.spin_offset)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Effects && Chrome")
        v2 = QVBoxLayout(grp2)
        self.chk_fade = QCheckBox("Enable smooth fade-in animation")
        fade_row = QHBoxLayout()
        fade_row.addWidget(QLabel("Fade duration:"))
        self.spin_fade_ms = QSpinBox()
        self.spin_fade_ms.setRange(50, 600)
        self.spin_fade_ms.setSingleStep(20)
        self.spin_fade_ms.setSuffix(" ms")
        fade_row.addWidget(self.spin_fade_ms)
        fade_row.addStretch(1)

        self.chk_header = QCheckBox("Show header bar (icon, filename, pin, open, close)")
        self.chk_footer = QCheckBox("Show footer bar (format details, size, resize grip)")
        self.chk_on_top = QCheckBox("Keep popup always on top of other windows")
        self.chk_remember_pin = QCheckBox("Remember dragged position when popup is pinned")
        v2.addWidget(self.chk_fade)
        v2.addLayout(fade_row)
        v2.addWidget(self.chk_header)
        v2.addWidget(self.chk_footer)
        v2.addWidget(self.chk_on_top)
        v2.addWidget(self.chk_remember_pin)
        layout.addWidget(grp2)

        layout.addStretch(1)
        return area

    def _on_theme_combo_changed(self) -> None:
        theme = self.cmb_theme.currentData()
        if theme:
            self._apply_theme(str(theme))

    def _build_formats_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        # Built-in category toggles
        grp = QGroupBox("Enabled File && Folder Preview Categories")
        v = QVBoxLayout(grp)
        v.setSpacing(7)

        self._cat_checks: dict[str, QCheckBox] = {}
        categories = [
            ("preview_video", "Videos  (MP4, MKV, AVI, MOV, WebM, FLV, WMV, 3GP, TS, MPG, etc.)"),
            ("preview_audio", "Audio  (MP3, WAV, FLAC, OGG, Opus, AAC, M4A, WMA, AIFF, MIDI, etc.)"),
            ("preview_images", "Images && Vector  (PNG, JPG, GIF, WebP, SVG, BMP, ICO, TIFF, PSD, TGA, etc.)"),
            ("preview_pdf", "PDF Documents  (.pdf multi-page viewer with zoom && navigation)"),
            ("preview_office", "Office && E-Books  (DOCX, XLSX, PPTX, ODT, ODS, ODP, EPUB, RTF)"),
            ("preview_code_text", "Code, Text, Markdown, HTML, JSON, CSV/TSV (500+ languages)"),
            ("preview_archives", "Archives  (ZIP, 7Z, TAR, GZ, BZ2, XZ, WHL, JAR, APK, VSIX, etc.)"),
            ("preview_folders", "Folders  (interactive directory contents browser with search)"),
            ("preview_fonts", "Fonts  (TTF, OTF, TTC live specimen viewer)"),
            ("preview_databases", "Databases  (SQLite .db / .sqlite / .sqlite3 read-only table inspector)"),
            ("preview_binary_fallback", "Universal Fallback  (EXE/DLL metadata, .lnk/.url shortcuts, Hex + ASCII + Hashes)"),
        ]
        for key, label in categories:
            cb = QCheckBox(label)
            self._cat_checks[key] = cb
            v.addWidget(cb)
        layout.addWidget(grp)

        # Custom formats manager
        cgrp = QGroupBox("Add Custom File Formats")
        cv = QVBoxLayout(cgrp)
        cv.setSpacing(8)
        cv.addWidget(
            QLabel("Map any extra file extension (e.g. .xyz, .log2, .myvid) to a ZeroClick previewer:")
        )

        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.edit_custom_ext = QLineEdit()
        self.edit_custom_ext.setPlaceholderText("Extension, e.g. .xyz")
        self.edit_custom_ext.returnPressed.connect(self._on_add_custom_format)
        add_row.addWidget(self.edit_custom_ext, 1)

        self.cmb_custom_cat = self._make_combo()
        for cat_key, cat_label in CUSTOM_FORMAT_CATEGORIES:
            self.cmb_custom_cat.addItem(cat_label, cat_key)
        self.cmb_custom_cat.setMinimumWidth(190)
        add_row.addWidget(self.cmb_custom_cat)

        self.btn_add_custom = QPushButton("+ Add Format")
        self.btn_add_custom.setObjectName("primaryBtn")
        self.btn_add_custom.clicked.connect(self._on_add_custom_format)
        add_row.addWidget(self.btn_add_custom)
        cv.addLayout(add_row)

        self.tbl_custom_formats = QTableWidget(0, 3)
        self.tbl_custom_formats.setHorizontalHeaderLabels(["Extension", "Preview As", "Action"])
        self.tbl_custom_formats.setAlternatingRowColors(True)
        self.tbl_custom_formats.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tbl_custom_formats.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.tbl_custom_formats.verticalHeader().setVisible(False)
        hdr = self.tbl_custom_formats.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tbl_custom_formats.setColumnWidth(2, 90)
        self.tbl_custom_formats.setMinimumHeight(130)
        cv.addWidget(self.tbl_custom_formats)

        layout.addWidget(cgrp)
        layout.addStretch(1)
        return area

    def _on_add_custom_format(self) -> None:
        raw = self.edit_custom_ext.text().strip().lower()
        if not raw:
            return
        # Allow adding comma-separated extensions at once
        cat = str(self.cmb_custom_cat.currentData() or "text")
        added = 0
        for part in raw.replace(";", ",").replace(" ", ",").split(","):
            ext = part.strip().lower()
            if not ext:
                continue
            if not ext.startswith("."):
                ext = "." + ext
            if len(ext) < 2 or any(ch in ext for ch in r'\/:*?"<>|'):
                continue
            self._custom_formats[ext] = cat
            added += 1
        if added == 0:
            QMessageBox.warning(self, "Invalid Extension", "Please enter a valid file extension such as .xyz or .mycode.")
            return
        self.edit_custom_ext.clear()
        self._refresh_custom_formats_table()

    def _remove_custom_format(self, ext: str) -> None:
        self._custom_formats.pop(ext, None)
        self._refresh_custom_formats_table()

    def _refresh_custom_formats_table(self) -> None:
        items = sorted(self._custom_formats.items(), key=lambda kv: kv[0])
        self.tbl_custom_formats.setRowCount(len(items))
        for row, (ext, cat) in enumerate(items):
            self.tbl_custom_formats.setItem(row, 0, QTableWidgetItem(ext))
            self.tbl_custom_formats.setItem(row, 1, QTableWidgetItem(_CATEGORY_LABELS.get(cat, cat)))
            rm_btn = QPushButton("Remove")
            rm_btn.setStyleSheet("padding: 3px 8px; font-size: 8.5pt;")
            rm_btn.clicked.connect(lambda _checked=False, e=ext: self._remove_custom_format(e))
            self.tbl_custom_formats.setCellWidget(row, 2, rm_btn)
            self.tbl_custom_formats.setRowHeight(row, 32)

    def _build_media_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        grp1 = QGroupBox("Video && Audio Player")
        v1 = QVBoxLayout(grp1)
        self.chk_vid_autoplay = QCheckBox("Autoplay video immediately on hover")
        self.chk_vid_muted = QCheckBox("Mute videos by default")
        self.chk_vid_loop = QCheckBox("Loop video playback")
        self.chk_aud_autoplay = QCheckBox("Autoplay audio immediately on hover")
        for w in (self.chk_vid_autoplay, self.chk_vid_muted, self.chk_vid_loop, self.chk_aud_autoplay):
            v1.addWidget(w)

        vol_row = QHBoxLayout()
        vol_row.addWidget(QLabel("Default volume:"))
        self.slider_volume = QSlider(Qt.Orientation.Horizontal)
        self.slider_volume.setRange(0, 100)
        self.lbl_volume = QLabel("75%")
        self.lbl_volume.setFixedWidth(40)
        self.slider_volume.valueChanged.connect(lambda v: self.lbl_volume.setText(f"{v}%"))
        vol_row.addWidget(self.slider_volume, 1)
        vol_row.addWidget(self.lbl_volume)
        v1.addLayout(vol_row)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Folders, Code && Limits")
        f2 = QFormLayout(grp2)
        self.chk_folder_hidden = QCheckBox("Show hidden/system files inside folder previews")
        self.chk_folder_sizes = QCheckBox("Compute total file size in folder summary")
        f2.addRow(self.chk_folder_hidden)
        f2.addRow(self.chk_folder_sizes)

        self.spin_folder_max = QSpinBox()
        self.spin_folder_max.setRange(50, 5000)
        self.spin_folder_max.setSingleStep(50)
        f2.addRow("Max folder items displayed:", self.spin_folder_max)

        self.spin_text_kb = QSpinBox()
        self.spin_text_kb.setRange(32, 8192)
        self.spin_text_kb.setSingleStep(64)
        self.spin_text_kb.setSuffix(" KB")
        f2.addRow("Max text/code preview read:", self.spin_text_kb)

        self.spin_hash_mb = QSpinBox()
        self.spin_hash_mb.setRange(1, 1024)
        self.spin_hash_mb.setSuffix(" MB")
        f2.addRow("Max file size for MD5/SHA-256 hash:", self.spin_hash_mb)

        self.spin_code_font = QSpinBox()
        self.spin_code_font.setRange(7, 22)
        self.spin_code_font.setSuffix(" pt")
        f2.addRow("Code font size:", self.spin_code_font)

        self.chk_code_wrap = QCheckBox("Wrap long lines in code viewer")
        self.chk_code_ln = QCheckBox("Show line numbers in code viewer")
        self.chk_md_render = QCheckBox("Render Markdown (.md) as formatted HTML by default")
        self.chk_exif = QCheckBox("Show camera EXIF bar on photos")
        for w in (self.chk_code_wrap, self.chk_code_ln, self.chk_md_render, self.chk_exif):
            f2.addRow(w)

        self.spin_pdf_zoom = QSpinBox()
        self.spin_pdf_zoom.setRange(25, 300)
        self.spin_pdf_zoom.setSingleStep(25)
        self.spin_pdf_zoom.setSuffix(" %  (100% = Fit width)")
        f2.addRow("PDF default zoom:", self.spin_pdf_zoom)
        layout.addWidget(grp2)

        layout.addStretch(1)
        return area

    def _build_exclusions_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        grp1 = QGroupBox("Excluded File Extensions")
        v1 = QVBoxLayout(grp1)
        v1.addWidget(QLabel("Comma-separated list of extensions to ignore (e.g. .tmp, .part, .crdownload):"))
        self.edit_excl_ext = QLineEdit()
        self.edit_excl_ext.setPlaceholderText(".tmp, .part, .bak")
        v1.addWidget(self.edit_excl_ext)
        layout.addWidget(grp1)

        grp2 = QGroupBox("Excluded Folders")
        v2 = QVBoxLayout(grp2)
        v2.addWidget(QLabel("One folder path per line. ZeroClick will not trigger inside these folders:"))
        self.edit_excl_folders = QPlainTextEdit()
        self.edit_excl_folders.setPlaceholderText("C:\\Windows\\System32\nD:\\Private")
        self.edit_excl_folders.setFixedHeight(160)
        v2.addWidget(self.edit_excl_folders)
        layout.addWidget(grp2)

        layout.addStretch(1)
        return area

    def _build_about_tab(self) -> QWidget:
        area, layout = _make_scroll_page()

        self._about_card = QFrame()
        self._about_card.setObjectName("aboutCard")
        cv = QVBoxLayout(self._about_card)
        cv.setContentsMargins(28, 20, 28, 20)
        cv.setSpacing(8)

        png_path = resource_path("assets/zeroclick.png")
        if png_path.exists():
            icon_lbl = QLabel()
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon_lbl.setStyleSheet("border: none; background: transparent;")
            icon_lbl.setPixmap(
                QPixmap(str(png_path)).scaled(
                    76, 76, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
                )
            )
            cv.addWidget(icon_lbl)

        self._about_name_lbl = QLabel(APP_NAME)
        self._about_name_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cv.addWidget(self._about_name_lbl)

        self._about_ver_lbl = QLabel(f"Version {APP_VERSION}  ·  Universal Windows Hover Previewer")
        self._about_ver_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cv.addWidget(self._about_ver_lbl)

        cv.addSpacing(4)
        self._about_desc_lbl = QLabel(APP_DESCRIPTION)
        self._about_desc_lbl.setWordWrap(True)
        self._about_desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._about_desc_lbl.setContentsMargins(12, 4, 12, 4)
        cv.addWidget(self._about_desc_lbl)

        cv.addSpacing(4)
        self._about_author_lbl = QLabel(f"Created by <b>{APP_AUTHOR}</b>")
        self._about_author_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cv.addWidget(self._about_author_lbl)

        links = QHBoxLayout()
        links.setSpacing(12)
        links.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._gh_btn = QPushButton("GitHub — nahid784")
        self._gh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._gh_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(APP_GITHUB_URL)))
        links.addWidget(self._gh_btn)

        self._li_btn = QPushButton("LinkedIn — nahidhasandev784")
        self._li_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._li_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(APP_LINKEDIN_URL)))
        links.addWidget(self._li_btn)

        cv.addLayout(links)

        self._about_raw_links = QLabel("")
        self._about_raw_links.setOpenExternalLinks(True)
        self._about_raw_links.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cv.addWidget(self._about_raw_links)

        layout.addWidget(self._about_card)

        data_row = QHBoxLayout()
        data_row.addWidget(QLabel(f"Settings stored at:  {APP_DATA_DIR}"))
        data_row.addStretch(1)
        open_dir_btn = QPushButton("Open Data Folder")
        open_dir_btn.clicked.connect(self._open_data_dir)
        data_row.addWidget(open_dir_btn)
        layout.addLayout(data_row)

        layout.addStretch(1)
        return area

    def _open_data_dir(self) -> None:
        APP_DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(APP_DATA_DIR))
        except Exception:
            pass

    def _set_combo_data(self, combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        combo.setCurrentIndex(max(0, idx))

    def _load_values(self) -> None:
        c = self.config
        self.chk_enabled.setChecked(bool(c.get("enabled", True)))
        self.chk_startup.setChecked(is_startup_enabled() or bool(c.get("start_with_windows", False)))
        self.chk_tray_notif.setChecked(bool(c.get("show_tray_notifications", True)))
        self.chk_ignore_fs.setChecked(bool(c.get("ignore_fullscreen", True)))
        self.chk_det_desktop.setChecked(bool(c.get("detect_desktop", True)))
        self.chk_det_explorer.setChecked(bool(c.get("detect_explorer", True)))
        self.chk_det_dialogs.setChecked(bool(c.get("detect_file_dialogs", True)))

        self.spin_hover_delay.setValue(int(c.get("hover_delay_ms", 400)))
        self.spin_hide_delay.setValue(int(c.get("hide_delay_ms", 300)))
        self.spin_auto_close.setValue(int(c.get("auto_close_seconds", 0)))
        self.spin_poll_ms.setValue(int(c.get("poll_interval_ms", 60)))
        self.chk_keep_popup_hover.setChecked(bool(c.get("keep_open_on_popup_hover", True)))
        self.chk_switch_instant.setChecked(bool(c.get("switch_instant_when_open", True)))
        self._set_combo_data(self.cmb_modifier, str(c.get("require_modifier", "none")))

        self.cmb_theme.blockSignals(True)
        self._set_combo_data(self.cmb_theme, str(c.get("theme", "dark")))
        self.cmb_theme.blockSignals(False)

        self.spin_width.setValue(int(c.get("popup_width", 680)))
        self.spin_height.setValue(int(c.get("popup_height", 500)))
        op_pct = int(round(float(c.get("popup_opacity", 0.97)) * 100))
        self.slider_opacity.setValue(max(55, min(100, op_pct)))
        self.lbl_opacity.setText(f"{self.slider_opacity.value()}%")
        self._set_combo_data(self.cmb_pos, str(c.get("position_mode", "smart")))
        self.spin_offset.setValue(int(c.get("cursor_offset_px", 24)))
        self.chk_fade.setChecked(bool(c.get("fade_animation", True)))
        self.spin_fade_ms.setValue(int(c.get("fade_duration_ms", 140)))
        self.chk_header.setChecked(bool(c.get("show_header", True)))
        self.chk_footer.setChecked(bool(c.get("show_footer", True)))
        self.chk_on_top.setChecked(bool(c.get("always_on_top", True)))
        self.chk_remember_pin.setChecked(bool(c.get("remember_pinned_position", True)))

        for key, cb in self._cat_checks.items():
            cb.setChecked(bool(c.get(key, True)))

        self._custom_formats = dict(c.get_custom_formats())
        self._refresh_custom_formats_table()

        self.chk_vid_autoplay.setChecked(bool(c.get("video_autoplay", True)))
        self.chk_vid_muted.setChecked(bool(c.get("video_muted", False)))
        self.chk_vid_loop.setChecked(bool(c.get("video_loop", True)))
        self.chk_aud_autoplay.setChecked(bool(c.get("audio_autoplay", True)))
        self.slider_volume.setValue(int(c.get("media_volume", 75)))
        self.lbl_volume.setText(f"{self.slider_volume.value()}%")
        self.chk_folder_hidden.setChecked(bool(c.get("folder_show_hidden", False)))
        self.chk_folder_sizes.setChecked(bool(c.get("folder_compute_sizes", True)))
        self.spin_folder_max.setValue(int(c.get("folder_max_items", 500)))
        self.spin_text_kb.setValue(int(c.get("max_text_preview_kb", 512)))
        self.spin_hash_mb.setValue(int(c.get("max_hash_size_mb", 50)))
        self.spin_code_font.setValue(int(c.get("code_font_size", 10)))
        self.chk_code_wrap.setChecked(bool(c.get("code_word_wrap", False)))
        self.chk_code_ln.setChecked(bool(c.get("code_line_numbers", True)))
        self.chk_md_render.setChecked(bool(c.get("markdown_render_html", True)))
        self.chk_exif.setChecked(bool(c.get("image_show_exif", True)))
        self.spin_pdf_zoom.setValue(int(c.get("pdf_default_zoom", 100)))

        self.edit_excl_ext.setText(str(c.get("excluded_extensions", "")))
        self.edit_excl_folders.setPlainText(str(c.get("excluded_folders", "")))

    def _save_values(self) -> None:
        startup_wanted = self.chk_startup.isChecked()
        set_startup_enabled(startup_wanted)

        updates = {
            "enabled": self.chk_enabled.isChecked(),
            "start_with_windows": startup_wanted,
            "show_tray_notifications": self.chk_tray_notif.isChecked(),
            "ignore_fullscreen": self.chk_ignore_fs.isChecked(),
            "detect_desktop": self.chk_det_desktop.isChecked(),
            "detect_explorer": self.chk_det_explorer.isChecked(),
            "detect_file_dialogs": self.chk_det_dialogs.isChecked(),
            "hover_delay_ms": self.spin_hover_delay.value(),
            "hide_delay_ms": self.spin_hide_delay.value(),
            "auto_close_seconds": self.spin_auto_close.value(),
            "poll_interval_ms": self.spin_poll_ms.value(),
            "keep_open_on_popup_hover": self.chk_keep_popup_hover.isChecked(),
            "switch_instant_when_open": self.chk_switch_instant.isChecked(),
            "require_modifier": self.cmb_modifier.currentData(),
            "theme": self.cmb_theme.currentData(),
            "popup_width": self.spin_width.value(),
            "popup_height": self.spin_height.value(),
            "popup_opacity": round(self.slider_opacity.value() / 100.0, 2),
            "position_mode": self.cmb_pos.currentData(),
            "cursor_offset_px": self.spin_offset.value(),
            "fade_animation": self.chk_fade.isChecked(),
            "fade_duration_ms": self.spin_fade_ms.value(),
            "show_header": self.chk_header.isChecked(),
            "show_footer": self.chk_footer.isChecked(),
            "always_on_top": self.chk_on_top.isChecked(),
            "remember_pinned_position": self.chk_remember_pin.isChecked(),
            "custom_formats": dict(self._custom_formats),
            "video_autoplay": self.chk_vid_autoplay.isChecked(),
            "video_muted": self.chk_vid_muted.isChecked(),
            "video_loop": self.chk_vid_loop.isChecked(),
            "audio_autoplay": self.chk_aud_autoplay.isChecked(),
            "media_volume": self.slider_volume.value(),
            "folder_show_hidden": self.chk_folder_hidden.isChecked(),
            "folder_compute_sizes": self.chk_folder_sizes.isChecked(),
            "folder_max_items": self.spin_folder_max.value(),
            "max_text_preview_kb": self.spin_text_kb.value(),
            "max_hash_size_mb": self.spin_hash_mb.value(),
            "code_font_size": self.spin_code_font.value(),
            "code_word_wrap": self.chk_code_wrap.isChecked(),
            "code_line_numbers": self.chk_code_ln.isChecked(),
            "markdown_render_html": self.chk_md_render.isChecked(),
            "image_show_exif": self.chk_exif.isChecked(),
            "pdf_default_zoom": self.spin_pdf_zoom.value(),
            "excluded_extensions": self.edit_excl_ext.text().strip(),
            "excluded_folders": self.edit_excl_folders.toPlainText().strip(),
        }
        for key, cb in self._cat_checks.items():
            updates[key] = cb.isChecked()
        self.config.update(updates)
        self._apply_theme(str(updates["theme"]))

    def _save_and_close(self) -> None:
        self._save_values()
        self.accept()

    def _on_reset(self) -> None:
        res = QMessageBox.question(
            self,
            "Reset Settings",
            "Reset all ZeroClick settings back to their default values?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res == QMessageBox.StandardButton.Yes:
            self.config.reset_defaults()
            set_startup_enabled(False)
            self._load_values()
            self._apply_theme(str(self.config.get("theme", "dark")))

    def show_about_tab(self) -> None:
        self.tabs.setCurrentIndex(self.tabs.count() - 1)
        self.show()
        self.raise_()
        self.activateWindow()

    def show_settings_tab(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
