"""Shared utility functions for ZeroClick."""

from __future__ import annotations

import ctypes
import datetime
import hashlib
import mimetypes
import os
import stat
import sys
import winreg
from pathlib import Path
from typing import Optional

from zeroclick import APP_NAME

# Magic byte signatures for universal file identification
_MAGIC_SIGNATURES: list[tuple[int, bytes, str]] = [
    (0, b"\x89PNG\r\n\x1a\n", "PNG Image"),
    (0, b"\xff\xd8\xff", "JPEG Image"),
    (0, b"GIF87a", "GIF Image (87a)"),
    (0, b"GIF89a", "GIF Image (89a)"),
    (0, b"BM", "Windows Bitmap (BMP)"),
    (0, b"II*\x00", "TIFF Image (Little-Endian)"),
    (0, b"MM\x00*", "TIFF Image (Big-Endian)"),
    (0, b"8BPS", "Adobe Photoshop (PSD)"),
    (0, b"\x00\x00\x01\x00", "Windows Icon (ICO)"),
    (0, b"\x00\x00\x02\x00", "Windows Cursor (CUR)"),
    (0, b"%PDF-", "PDF Document"),
    (0, b"PK\x03\x04", "ZIP / Office Open XML / JAR / APK Archive"),
    (0, b"PK\x05\x06", "ZIP Archive (Empty)"),
    (0, b"Rar!\x1a\x07\x01\x00", "RAR Archive (v5+)"),
    (0, b"Rar!\x1a\x07\x00", "RAR Archive (v4)"),
    (0, b"7z\xbc\xaf\x27\x1c", "7-Zip Archive"),
    (0, b"\x1f\x8b\x08", "GZIP Compressed Data"),
    (0, b"BZh", "BZIP2 Compressed Data"),
    (0, b"\xfd7zXZ\x00", "XZ Compressed Data"),
    (0, b"SQLite format 3\x00", "SQLite 3 Database"),
    (0, b"MZ", "Windows Executable / DLL (PE/MZ)"),
    (0, b"\x7fELF", "Linux ELF Executable"),
    (0, b"\xca\xfe\xba\xbe", "Java Class / Mach-O Fat Binary"),
    (0, b"ID3", "MP3 Audio (ID3v2)"),
    (0, b"\xff\xfb", "MP3 Audio (MPEG-1 Layer 3)"),
    (0, b"fLaC", "FLAC Lossless Audio"),
    (0, b"OggS", "Ogg Container (Audio/Video)"),
    (0, b"\x1a\x45\xdf\xa3", "Matroska / WebM Video (MKV/WEBM)"),
    (0, b"FLV\x01", "Flash Video (FLV)"),
    (0, b"{\\rtf", "Rich Text Format (RTF)"),
    (0, b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "Microsoft OLE Compound File (DOC/XLS/PPT/MSI)"),
    (0, b"\x00\x01\x00\x00\x00", "TrueType Font (TTF)"),
    (0, b"OTTO", "OpenType Font (OTF)"),
    (0, b"wOFF", "WOFF Web Font"),
    (0, b"wOF2", "WOFF2 Web Font"),
    (0, b"L\x00\x00\x00\x01\x14\x02\x00", "Windows Shell Link (.lnk)"),
    (0, b"CD001", "ISO 9660 Disk Image"),
    (0, b"MSCF", "Microsoft Cabinet (CAB)"),
    (0, b"PAR1", "Apache Parquet"),
    (0, b"\x93NUMPY", "NumPy Array (.npy)"),
]


def resource_path(relative: str) -> Path:
    """Resolve resource paths in both dev mode and PyInstaller frozen mode."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def format_size(num_bytes: int) -> str:
    """Human-readable file size."""
    if num_bytes < 0:
        return "—"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    value = float(num_bytes)
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        value /= 1024.0
        if value < 1024.0:
            return f"{value:.2f} {unit}" if value < 10 else f"{value:.1f} {unit}"
    return f"{value:.1f} EB"


def format_duration(ms: int) -> str:
    """Format milliseconds into MM:SS or HH:MM:SS."""
    if ms < 0:
        ms = 0
    total_sec = int(ms // 1000)
    hours, rem = divmod(total_sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def format_timestamp(ts: float) -> str:
    try:
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "—"


def detect_magic(data: bytes) -> Optional[str]:
    """Identify file type from leading magic bytes."""
    if not data:
        return "Empty File (0 bytes)"
    if len(data) >= 12 and data[:4] == b"RIFF":
        tag = data[8:12]
        if tag == b"WAVE":
            return "WAV Audio (RIFF)"
        if tag == b"AVI ":
            return "AVI Video (RIFF)"
        if tag == b"WEBP":
            return "WebP Image (RIFF)"
        return f"RIFF Container ({tag.decode('ascii', errors='replace')})"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12].decode("ascii", errors="replace").strip()
        return f"ISO Media / MP4 / MOV / HEIF (ftyp:{brand})"
    if len(data) >= 262 and data[257:262] == b"ustar":
        return "POSIX TAR Archive"
    for offset, sig, desc in _MAGIC_SIGNATURES:
        if len(data) >= offset + len(sig) and data[offset : offset + len(sig)] == sig:
            return desc
    return None


def guess_mime(path: str) -> str:
    mime, _ = mimetypes.guess_type(path)
    if mime:
        return mime
    if os.path.isdir(path):
        return "inode/directory"
    return "application/octet-stream"


def is_probably_text(path: str, sample_size: int = 8192) -> bool:
    """Heuristic check for whether an unknown file contains readable text."""
    try:
        with open(path, "rb") as f:
            chunk = f.read(sample_size)
        if not chunk:
            return True
        if b"\x00" in chunk:
            # Check UTF-16 BOM
            if chunk.startswith((b"\xff\xfe", b"\xfe\xff")):
                return True
            return False
        # Try decoding as UTF-8
        try:
            chunk.decode("utf-8")
            return True
        except UnicodeDecodeError:
            pass
        # Printable byte ratio fallback (Latin-1 text)
        printable = sum(1 for b in chunk if b in (9, 10, 13) or 32 <= b <= 126 or b >= 128)
        return (printable / len(chunk)) > 0.88
    except Exception:
        return False


def get_file_attributes_str(path: str) -> str:
    """Return human-readable Windows file attributes."""
    try:
        st = os.stat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        labels = []
        if attrs & stat.FILE_ATTRIBUTE_READONLY:
            labels.append("Read-only")
        if attrs & stat.FILE_ATTRIBUTE_HIDDEN:
            labels.append("Hidden")
        if attrs & stat.FILE_ATTRIBUTE_SYSTEM:
            labels.append("System")
        if attrs & stat.FILE_ATTRIBUTE_ARCHIVE:
            labels.append("Archive")
        if attrs & stat.FILE_ATTRIBUTE_COMPRESSED:
            labels.append("Compressed")
        if attrs & stat.FILE_ATTRIBUTE_ENCRYPTED:
            labels.append("Encrypted")
        return ", ".join(labels) if labels else "Normal"
    except Exception:
        return "—"


def compute_hashes(path: str, max_bytes: int) -> tuple[str, str]:
    """Compute MD5 and SHA-256 hashes if file size <= max_bytes."""
    try:
        size = os.path.getsize(path)
        if size > max_bytes:
            return (f"Skipped (> {format_size(max_bytes)})", f"Skipped (> {format_size(max_bytes)})")
        md5 = hashlib.md5()
        sha256 = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                block = f.read(65536)
                if not block:
                    break
                md5.update(block)
                sha256.update(block)
        return md5.hexdigest(), sha256.hexdigest()
    except Exception as exc:
        return (f"Error: {exc}", f"Error: {exc}")


def is_hidden_path(path: str) -> bool:
    name = os.path.basename(path)
    if name.startswith(".") and name not in (".", ".."):
        return True
    try:
        attrs = getattr(os.stat(path), "st_file_attributes", 0)
        return bool(attrs & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))
    except Exception:
        return False


def format_hex_dump(data: bytes, bytes_per_line: int = 16) -> str:
    """Format raw bytes as a crisp classic Hex + ASCII dump."""
    lines: list[str] = []
    for offset in range(0, len(data), bytes_per_line):
        chunk = data[offset : offset + bytes_per_line]
        hex_left = " ".join(f"{b:02X}" for b in chunk[:8])
        hex_right = " ".join(f"{b:02X}" for b in chunk[8:])
        hex_part = f"{hex_left:<23}  {hex_right:<23}"
        ascii_part = "".join(chr(b) if 32 <= b <= 126 else "." for b in chunk)
        lines.append(f"{offset:08X}  {hex_part}  |{ascii_part}|")
    return "\n".join(lines)


# ---------- Windows Startup Registry ----------

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def get_startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    entry = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{sys.executable}" "{entry}"'


def is_startup_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_NAME)
            return bool(val)
    except OSError:
        return False


def set_startup_enabled(enabled: bool) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, get_startup_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


# ---------- Windows Fullscreen & Input Helpers ----------

def is_fullscreen_foreground(exclude_hwnds: set[int] | None = None) -> bool:
    """Return True if the foreground window covers its entire monitor (game/video fullscreen)."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        if exclude_hwnds and hwnd in exclude_hwnds:
            return False
        # Ignore desktop / shell windows
        cls_buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls_buf, 256)
        if cls_buf.value in ("Progman", "WorkerW", "Shell_TrayWnd", "CabinetWClass", "ExploreWClass"):
            return False

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                        ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]

        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False
        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(mi)):
            return False
        mr = mi.rcMonitor
        return (rect.left <= mr.left and rect.top <= mr.top and
                rect.right >= mr.right and rect.bottom >= mr.bottom)
    except Exception:
        return False


def is_mouse_button_down() -> bool:
    """Check if left, right, or middle mouse button is currently pressed."""
    try:
        user32 = ctypes.windll.user32
        return bool(
            (user32.GetAsyncKeyState(0x01) & 0x8000) or  # VK_LBUTTON
            (user32.GetAsyncKeyState(0x02) & 0x8000) or  # VK_RBUTTON
            (user32.GetAsyncKeyState(0x04) & 0x8000)     # VK_MBUTTON
        )
    except Exception:
        return False


def is_modifier_pressed(modifier: str) -> bool:
    """Check if required modifier key (none|shift|ctrl|alt) is currently held."""
    mod = (modifier or "none").lower()
    if mod == "none":
        return True
    try:
        user32 = ctypes.windll.user32
        vk_map = {
            "shift": 0x10,
            "ctrl": 0x11,
            "alt": 0x12,
        }
        vk = vk_map.get(mod)
        if vk is None:
            return True
        return bool(user32.GetAsyncKeyState(vk) & 0x8000)
    except Exception:
        return False


def open_with_default_app(path: str) -> None:
    """Open file or folder with its default Windows handler."""
    try:
        os.startfile(path)
    except Exception:
        pass


def reveal_in_explorer(path: str) -> None:
    """Open Windows Explorer and select the given file/folder."""
    import subprocess
    norm = os.path.normpath(path)
    try:
        subprocess.Popen(["explorer.exe", f"/select,{norm}"])
    except Exception:
        pass
