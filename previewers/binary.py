"""Universal Binary, PE/EXE Metadata, Shortcut (.lnk/.url), and Hex Inspector."""

from __future__ import annotations

import configparser
import datetime
import html
import os

from PySide6.QtCore import QFileInfo, Qt
from PySide6.QtWidgets import (
    QFileIconProvider,
    QHBoxLayout,
    QLabel,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import (
    compute_hashes,
    detect_magic,
    format_hex_dump,
    format_size,
    format_timestamp,
    get_file_attributes_str,
    guess_mime,
)

SHORTCUT_EXTENSIONS = {".lnk", ".url"}
PE_EXTENSIONS = {".exe", ".dll", ".sys", ".pyd", ".ocx", ".scr"}


def _read_lnk_info(path: str) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        import win32com.client
        shell = win32com.client.Dispatch("WScript.Shell")
        sc = shell.CreateShortcut(path)
        if sc.TargetPath:
            info["Target"] = str(sc.TargetPath)
        if sc.Arguments:
            info["Arguments"] = str(sc.Arguments)
        if sc.WorkingDirectory:
            info["Working Dir"] = str(sc.WorkingDirectory)
        if sc.Description:
            info["Description"] = str(sc.Description)
    except Exception:
        pass
    return info


def _read_url_info(path: str) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        cp = configparser.ConfigParser(interpolation=None)
        cp.read(path, encoding="utf-8")
        if cp.has_section("InternetShortcut"):
            for k in ("URL", "IconFile", "HotKey"):
                if cp.has_option("InternetShortcut", k):
                    info[k] = cp.get("InternetShortcut", k)
    except Exception:
        pass
    return info


def _read_pe_info(path: str) -> dict[str, str]:
    info: dict[str, str] = {}
    try:
        import pefile
        pe = pefile.PE(path, fast_load=True)
        machine_map = {
            0x014C: "x86 (32-bit)",
            0x8664: "x64 (64-bit)",
            0xAA64: "ARM64",
            0x01C0: "ARM",
        }
        m = pe.FILE_HEADER.Machine
        info["Architecture"] = machine_map.get(m, f"0x{m:04X}")
        ts = pe.FILE_HEADER.TimeDateStamp
        if ts:
            info["Compiled"] = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        info["Sections"] = str(pe.FILE_HEADER.NumberOfSections)
        sub_map = {1: "Native", 2: "Windows GUI", 3: "Windows Console", 9: "Windows CE"}
        info["Subsystem"] = sub_map.get(pe.OPTIONAL_HEADER.Subsystem, str(pe.OPTIONAL_HEADER.Subsystem))
        pe.close()
    except Exception:
        pass
    return info


class BinaryPreviewWidget(BasePreviewWidget):
    category_label = "Inspector"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._icon_provider = QFileIconProvider()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Top icon + title banner
        top = QWidget()
        top.setStyleSheet(
            f"background-color: {palette.bg_elevated}; border-bottom: 1px solid {palette.border};"
        )
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 12, 16, 12)
        tl.setSpacing(14)

        self._icon_lbl = QLabel()
        self._icon_lbl.setFixedSize(48, 48)
        self._icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_lbl.setStyleSheet("border: none;")
        tl.addWidget(self._icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._name_lbl = QLabel("")
        self._name_lbl.setStyleSheet(f"font-size: 12pt; font-weight: 700; color: {palette.text}; border: none;")
        title_col.addWidget(self._name_lbl)

        self._sig_lbl = QLabel("")
        self._sig_lbl.setStyleSheet(f"font-size: 9pt; color: {palette.accent}; border: none;")
        title_col.addWidget(self._sig_lbl)
        tl.addLayout(title_col, 1)

        layout.addWidget(top)

        self._browser = QTextBrowser(self)
        self._browser.setOpenExternalLinks(True)
        self._browser.setStyleSheet(
            f"QTextBrowser {{ background-color: {palette.bg_input}; color: {palette.text}; border: none; padding: 12px; }}"
        )
        layout.addWidget(self._browser, 1)

    def load_path(self, path: str) -> None:
        p = self.palette
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        icon = self._icon_provider.icon(QFileInfo(path))
        self._icon_lbl.setPixmap(icon.pixmap(44, 44))
        self._name_lbl.setText(name)

        try:
            st = os.stat(path)
            size = st.st_size
            ctime = format_timestamp(st.st_ctime)
            mtime = format_timestamp(st.st_mtime)
            atime = format_timestamp(st.st_atime)
        except Exception:
            size = 0
            ctime = mtime = atime = "—"

        sample = b""
        try:
            with open(path, "rb") as f:
                sample = f.read(4096)
        except Exception:
            pass

        magic = detect_magic(sample) or "Unknown Binary Format"
        mime = guess_mime(path)
        self._sig_lbl.setText(magic)

        rows: list[tuple[str, str]] = [
            ("Location", path),
            ("Extension", ext or "(none)"),
            ("MIME Type", mime),
            ("Magic Signature", magic),
            ("Size", f"{format_size(size)} ({size:,} bytes)"),
            ("Modified", mtime),
            ("Created", ctime),
            ("Accessed", atime),
            ("Attributes", get_file_attributes_str(path)),
        ]

        if ext == ".lnk":
            for k, v in _read_lnk_info(path).items():
                rows.insert(1, (k, v))
        elif ext == ".url":
            for k, v in _read_url_info(path).items():
                rows.insert(1, (k, v))
        elif ext in PE_EXTENSIONS:
            for k, v in _read_pe_info(path).items():
                rows.append((k, v))

        max_hash_mb = int(self.settings.get("max_hash_size_mb", 50))
        md5_val, sha_val = compute_hashes(path, max_hash_mb * 1024 * 1024)
        rows.append(("MD5", md5_val))
        rows.append(("SHA-256", sha_val))

        table_rows = "".join(
            f"<tr><td class='k'>{html.escape(k)}</td><td class='v'>{html.escape(v)}</td></tr>"
            for k, v in rows
        )

        hex_dump = format_hex_dump(sample[:1024]) if sample else "(File is empty or unreadable)"
        self._browser.setHtml(
            f"<html><head><style>"
            f"body {{ background:{p.bg_input}; color:{p.text}; font-family:'Segoe UI',sans-serif; font-size:9.5pt; }}"
            f"table {{ border-collapse:collapse; width:100%; margin-bottom:14px; }}"
            f"td {{ padding:4px 8px; border-bottom:1px solid {p.border}; vertical-align:top; }}"
            f"td.k {{ color:{p.accent}; font-weight:600; width:130px; white-space:nowrap; }}"
            f"td.v {{ color:{p.text}; word-break:break-all; }}"
            f"h3 {{ color:{p.accent}; font-size:9.5pt; margin:10px 0 6px 0; }}"
            f"pre {{ background:{p.bg_elevated}; border:1px solid {p.border}; border-radius:6px; padding:10px; "
            f"font-family:'Cascadia Code','Consolas',monospace; font-size:8.5pt; color:{p.text_muted}; }}"
            f"</style></head><body>"
            f"<table>{table_rows}</table>"
            f"<h3>Hex Preview (first {min(len(sample), 1024)} bytes)</h3>"
            f"<pre>{html.escape(hex_dump)}</pre>"
            f"</body></html>"
        )
        self.set_footer_summary(f"{ext.upper().lstrip('.') or 'BINARY'}  ·  {format_size(size)}")
