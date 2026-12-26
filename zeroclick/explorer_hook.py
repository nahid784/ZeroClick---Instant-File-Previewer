"""Windows Explorer, Desktop, and File Dialog hover detection engine.

Runs on a dedicated background thread (STA COM apartment) using Windows
UI Automation (IUIAutomation::ElementFromPoint) + Shell COM (IShellWindows)
to accurately resolve the file or folder currently beneath the mouse cursor.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

UIA_ListItemControlTypeId = 50007
UIA_TreeItemControlTypeId = 50008
UIA_DataItemControlTypeId = 50029
UIA_HeaderControlTypeId = 50034
UIA_HeaderItemControlTypeId = 50035
UIA_ScrollBarControlTypeId = 50014
UIA_ButtonControlTypeId = 50000
UIA_EditControlTypeId = 50004
UIA_MenuItemControlTypeId = 50011

GA_ROOT = 2

_DESKTOP_CLASSES = {"Progman", "WorkerW"}
_EXPLORER_CLASSES = {"CabinetWClass", "ExploreWClass"}
_DIALOG_CLASSES = {"#32770"}

_IGNORED_NAMES = {
    "", "Name", "Date modified", "Date created", "Type", "Size", "Date",
    "Desktop", "Items View", "Navigation Pane", "Quick access", "Home",
    "This PC", "Network", "Recycle Bin", "Control Panel", "Libraries",
    "Gallery", "OneDrive", "Linux",
}

user32 = ctypes.windll.user32


def _get_class_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _get_window_text(hwnd: int) -> str:
    if not hwnd:
        return ""
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _get_cursor_pos() -> tuple[int, int]:
    pt = wt.POINT()
    if user32.GetCursorPos(ctypes.byref(pt)):
        return int(pt.x), int(pt.y)
    return 0, 0


def _get_desktop_folders() -> list[str]:
    """Return both current user's Desktop and Public Desktop paths."""
    folders: list[str] = []
    try:
        shell32 = ctypes.windll.shell32
        buf = ctypes.create_unicode_buffer(260)
        # CSIDL_DESKTOPDIRECTORY = 0x0010, CSIDL_COMMON_DESKTOPDIRECTORY = 0x0019
        for csidl in (0x0010, 0x0019):
            if shell32.SHGetFolderPathW(0, csidl, 0, 0, buf) == 0 and buf.value:
                p = os.path.normpath(buf.value)
                if os.path.isdir(p) and p not in folders:
                    folders.append(p)
    except Exception:
        pass
    if not folders:
        fallback = os.path.join(os.path.expanduser("~"), "Desktop")
        if os.path.isdir(fallback):
            folders.append(fallback)
    return folders


def _resolve_active_explorer_tab_hwnd(root_hwnd: int) -> int:
    """In Windows 11 tabbed File Explorer, find the active ShellTabWindowClass child."""
    found = [0]

    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _cb(hwnd: int, _lparam: int) -> bool:
        if _get_class_name(hwnd) == "ShellTabWindowClass":
            if user32.IsWindowVisible(hwnd):
                found[0] = hwnd
                return False
        return True

    try:
        user32.EnumChildWindows(root_hwnd, WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found[0]


def _has_child_class(parent_hwnd: int, target_classes: set[str]) -> bool:
    found = [False]
    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _cb(hwnd: int, _lparam: int) -> bool:
        if _get_class_name(hwnd) in target_classes:
            found[0] = True
            return False
        return True

    try:
        user32.EnumChildWindows(parent_hwnd, WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found[0]


@dataclass(frozen=True)
class HoverTarget:
    path: str
    is_dir: bool
    cursor_x: int
    cursor_y: int
    source: str  # "desktop" | "explorer" | "dialog"
    item_rect: tuple[int, int, int, int] = (0, 0, 0, 0)


class _DirCache:
    """Short-lived directory listing cache for fast extension-hidden resolution."""

    def __init__(self, ttl_sec: float = 1.2) -> None:
        self.ttl = ttl_sec
        self._cache: dict[str, tuple[float, dict[str, str], dict[str, str]]] = {}

    def lookup(self, folder: str, display_name: str) -> Optional[str]:
        if not folder or not os.path.isdir(folder):
            return None
        # Direct match first (fastest, works when extensions are shown or for folders)
        direct = os.path.join(folder, display_name)
        if os.path.exists(direct):
            return direct

        now = time.monotonic()
        entry = self._cache.get(folder)
        if entry is None or (now - entry[0]) > self.ttl:
            exact_map: dict[str, str] = {}
            stem_map: dict[str, str] = {}
            try:
                with os.scandir(folder) as it:
                    for de in it:
                        full = de.path
                        name_low = de.name.lower()
                        exact_map[name_low] = full
                        stem, ext = os.path.splitext(de.name)
                        if ext:
                            stem_low = stem.lower()
                            # Prefer non-hidden / first hit
                            stem_map.setdefault(stem_low, full)
            except Exception:
                return None
            entry = (now, exact_map, stem_map)
            self._cache[folder] = entry

        _, exact_map, stem_map = entry
        key = display_name.lower()
        if key in exact_map:
            return exact_map[key]
        if key in stem_map:
            return stem_map[key]
        # Shortcuts (.lnk / .url) always hide their extension in Windows Explorer
        for ext in (".lnk", ".url"):
            if (key + ext) in exact_map:
                return exact_map[key + ext]
        return None


class ExplorerHoverDetector:
    """Resolves hovered file/folder paths in Windows Explorer, Desktop & Dialogs."""

    def __init__(self) -> None:
        self._uia = None
        self._walker = None
        self._shell_app = None
        self._desktop_folders = _get_desktop_folders()
        self._dir_cache = _DirCache(ttl_sec=1.2)
        self._dialog_folder_cache: dict[int, tuple[float, str]] = {}

    def initialize(self) -> bool:
        """Initialize COM UIAutomation & Shell.Application on the calling thread."""
        try:
            import comtypes.client
            try:
                from comtypes.gen import UIAutomationClient as uia_mod
            except Exception:
                uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
            self._uia = comtypes.client.CreateObject(
                uia_mod.CUIAutomation,
                interface=uia_mod.IUIAutomation,
            )
            self._walker = self._uia.ControlViewWalker
        except Exception:
            self._uia = None
            self._walker = None
            return False

        try:
            import win32com.client
            self._shell_app = win32com.client.Dispatch("Shell.Application")
        except Exception:
            self._shell_app = None
        return True

    def close(self) -> None:
        self._uia = None
        self._walker = None
        self._shell_app = None

    def _get_explorer_folder(self, root_hwnd: int) -> Optional[str]:
        """Get the active folder filesystem path for a File Explorer window."""
        if self._shell_app is None:
            try:
                import win32com.client
                self._shell_app = win32com.client.Dispatch("Shell.Application")
            except Exception:
                return None

        active_tab = _resolve_active_explorer_tab_hwnd(root_hwnd)
        fallback_path: Optional[str] = None
        try:
            windows = self._shell_app.Windows()
            count = windows.Count
            for i in range(count):
                try:
                    w = windows.Item(i)
                    if w is None:
                        continue
                    if int(w.HWND) != int(root_hwnd):
                        continue
                    doc = w.Document
                    folder = doc.Folder
                    self_item = folder.Self
                    path = str(self_item.Path or "")
                    if not path or not os.path.isdir(path):
                        continue
                    # For Windows 11 tabbed Explorer, match active tab via FocusedItem/View
                    if active_tab:
                        try:
                            # Some versions expose Application/View window handle
                            folder_hwnd = getattr(doc, "HWND", 0)
                            if folder_hwnd and int(folder_hwnd) == int(active_tab):
                                return path
                        except Exception:
                            pass
                        # Store last matching path as fallback
                        fallback_path = path
                    else:
                        return path
                except Exception:
                    continue
        except Exception:
            self._shell_app = None

        if fallback_path:
            # Try matching title against explorer window text for tabbed Win11
            win_title = _get_window_text(root_hwnd).strip()
            if win_title and self._shell_app is not None:
                try:
                    windows = self._shell_app.Windows()
                    for i in range(windows.Count):
                        w = windows.Item(i)
                        if w and int(w.HWND) == int(root_hwnd):
                            p = str(w.Document.Folder.Self.Path or "")
                            if p and os.path.isdir(p):
                                base = os.path.basename(p.rstrip("\\/")) or p
                                if base and base.lower() in win_title.lower():
                                    return p
                except Exception:
                    pass
        return fallback_path

    def _get_dialog_folder(self, root_hwnd: int) -> Optional[str]:
        """Best-effort address bar extraction for Open/Save file dialogs."""
        now = time.monotonic()
        cached = self._dialog_folder_cache.get(root_hwnd)
        if cached and (now - cached[0]) < 0.8:
            return cached[1] or None

        folder: Optional[str] = None
        if self._uia is not None:
            try:
                root_el = self._uia.ElementFromHandle(root_hwnd)
                if root_el is not None:
                    # Find Toolbar element whose Name starts with "Address: "
                    cond = self._uia.CreatePropertyCondition(30003, 50021)  # ControlType == ToolBar
                    toolbars = root_el.FindAll(4, cond)  # TreeScope_Descendants
                    if toolbars:
                        for i in range(toolbars.Length):
                            tb = toolbars.GetElement(i)
                            nm = str(tb.CurrentName or "")
                            for prefix in ("Address: ", "Location: "):
                                if nm.startswith(prefix):
                                    cand = nm[len(prefix):].strip()
                                    if os.path.isdir(cand):
                                        folder = cand
                                        break
                            if folder:
                                break
            except Exception:
                pass
        self._dialog_folder_cache[root_hwnd] = (now, folder or "")
        return folder

    def _extract_item_name_and_rect(
        self, x: int, y: int, source: str
    ) -> tuple[Optional[str], tuple[int, int, int, int], Optional[str]]:
        """Use UIAutomation to get hovered item display name, rect, and optional full path."""
        if self._uia is None or self._walker is None:
            return None, (0, 0, 0, 0), None

        try:
            pt = wt.POINT(x, y)
            el = self._uia.ElementFromPoint(pt)
            if el is None:
                return None, (0, 0, 0, 0), None

            cur = el
            for _ in range(5):
                if cur is None:
                    break
                ctype = int(cur.CurrentControlType)
                if ctype in (
                    UIA_HeaderControlTypeId,
                    UIA_HeaderItemControlTypeId,
                    UIA_ScrollBarControlTypeId,
                    UIA_ButtonControlTypeId,
                    UIA_MenuItemControlTypeId,
                ):
                    return None, (0, 0, 0, 0), None

                cls = str(cur.CurrentClassName or "")
                # Stop before leaving list area
                if cls in ("SysListView32", "SHELLDLL_DefView", "UIItemsView", "DirectUIHWND", "CabinetWClass", "Progman", "WorkerW"):
                    break

                if ctype in (UIA_ListItemControlTypeId, UIA_DataItemControlTypeId):
                    # Verify cursor is actually inside the item's bounding rect
                    rect = cur.CurrentBoundingRectangle
                    r = (int(rect.left), int(rect.top), int(rect.right), int(rect.bottom))
                    if r[2] <= r[0] or r[3] <= r[1]:
                        return None, (0, 0, 0, 0), None
                    if not (r[0] - 2 <= x <= r[2] + 2 and r[1] - 2 <= y <= r[3] + 2):
                        return None, (0, 0, 0, 0), None
                    name = str(cur.CurrentName or "").strip()
                    if not name or name in _IGNORED_NAMES:
                        return None, (0, 0, 0, 0), None
                    # Ignore absurdly huge container items (e.g. entire viewport)
                    if (r[2] - r[0]) > 1800 and (r[3] - r[1]) > 700:
                        return None, (0, 0, 0, 0), None

                    # Check if ValuePattern directly gives a path (rare, nice bonus)
                    full_path: Optional[str] = None
                    try:
                        # Sometimes UIAutomation exposes full path in HelpText or Value
                        help_text = str(cur.CurrentHelpText or "").strip()
                        if help_text and os.path.exists(help_text):
                            full_path = help_text
                    except Exception:
                        pass
                    return name, r, full_path

                # In Explorer Details view, hovering a cell returns Edit/Text inside UIItem
                if ctype == UIA_EditControlTypeId and cls == "UIProperty":
                    cur = self._walker.GetParentElement(cur)
                    continue

                # Avoid picking up tree items in the sidebar unless needed
                if ctype == UIA_TreeItemControlTypeId:
                    return None, (0, 0, 0, 0), None

                cur = self._walker.GetParentElement(cur)
        except Exception:
            return None, (0, 0, 0, 0), None

        return None, (0, 0, 0, 0), None

    def _match_explorer_item_via_com(self, root_hwnd: int, display_name: str) -> Optional[str]:
        """Fallback: match item by Shell FolderItem.Name (handles localized/renamed/hidden ext)."""
        if self._shell_app is None:
            return None
        try:
            windows = self._shell_app.Windows()
            key = display_name.lower()
            for i in range(windows.Count):
                w = windows.Item(i)
                if not w or int(w.HWND) != int(root_hwnd):
                    continue
                items = w.Document.Folder.Items()
                # Fast cap to avoid hanging on gigantic 50k-file folders
                if items.Count > 2000:
                    continue
                for j in range(items.Count):
                    it = items.Item(j)
                    if str(it.Name or "").lower() == key:
                        p = str(it.Path or "")
                        if p and os.path.exists(p):
                            return p
        except Exception:
            pass
        return None

    def probe_at(
        self,
        x: int,
        y: int,
        exclude_hwnds: set[int],
        detect_desktop: bool = True,
        detect_explorer: bool = True,
        detect_dialogs: bool = True,
    ) -> Optional[HoverTarget]:
        """Return the HoverTarget under screen coords (x, y), or None."""
        hwnd = user32.WindowFromPoint(wt.POINT(x, y))
        if not hwnd:
            return None
        root_hwnd = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
        if root_hwnd in exclude_hwnds or hwnd in exclude_hwnds:
            return None

        root_cls = _get_class_name(root_hwnd)
        child_cls = _get_class_name(hwnd)

        source: Optional[str] = None
        if root_cls in _DESKTOP_CLASSES and detect_desktop:
            if child_cls == "SysListView32" or _has_child_class(root_hwnd, {"SysListView32"}):
                # Ensure cursor isn't on taskbar or unrelated widget
                if child_cls in ("SysListView32", "SHELLDLL_DefView"):
                    source = "desktop"
        elif root_cls in _EXPLORER_CLASSES and detect_explorer:
            if child_cls in ("DirectUIHWND", "SysListView32", "SHELLDLL_DefView", "UIItemsView"):
                source = "explorer"
        elif root_cls in _DIALOG_CLASSES and detect_dialogs:
            if child_cls in ("DirectUIHWND", "SysListView32", "SHELLDLL_DefView", "UIItemsView"):
                source = "dialog"

        if not source:
            return None

        item_name, rect, direct_path = self._extract_item_name_and_rect(x, y, source)
        if not item_name and not direct_path:
            return None

        resolved: Optional[str] = direct_path
        if not resolved and item_name:
            if source == "desktop":
                for df in self._desktop_folders:
                    cand = self._dir_cache.lookup(df, item_name)
                    if cand:
                        resolved = cand
                        break
            elif source == "explorer":
                folder = self._get_explorer_folder(root_hwnd)
                if folder:
                    resolved = self._dir_cache.lookup(folder, item_name)
                if not resolved:
                    resolved = self._match_explorer_item_via_com(root_hwnd, item_name)
            elif source == "dialog":
                folder = self._get_dialog_folder(root_hwnd)
                if folder:
                    resolved = self._dir_cache.lookup(folder, item_name)

        if not resolved or not os.path.exists(resolved):
            return None

        return HoverTarget(
            path=os.path.normpath(resolved),
            is_dir=os.path.isdir(resolved),
            cursor_x=x,
            cursor_y=y,
            source=source,
            item_rect=rect,
        )


class HoverWatcherThread(threading.Thread):
    """Background polling thread emitting hover updates via callback."""

    def __init__(
        self,
        get_settings: Callable[[], dict],
        get_exclude_hwnds: Callable[[], set[int]],
        on_probe: Callable[[Optional[HoverTarget], int, int], None],
    ) -> None:
        super().__init__(name="ZeroClickHoverWatcher", daemon=True)
        self._get_settings = get_settings
        self._get_exclude_hwnds = get_exclude_hwnds
        self._on_probe = on_probe
        self._stop_event = threading.Event()
        self._detector = ExplorerHoverDetector()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:
            pythoncom = None

        self._detector.initialize()
        try:
            while not self._stop_event.is_set():
                settings = self._get_settings()
                poll_ms = max(25, int(settings.get("poll_interval_ms", 60)))
                cx, cy = _get_cursor_pos()

                if not settings.get("enabled", True):
                    self._on_probe(None, cx, cy)
                    self._stop_event.wait(0.15)
                    continue

                exclude = self._get_exclude_hwnds()
                target = self._detector.probe_at(
                    cx,
                    cy,
                    exclude_hwnds=exclude,
                    detect_desktop=bool(settings.get("detect_desktop", True)),
                    detect_explorer=bool(settings.get("detect_explorer", True)),
                    detect_dialogs=bool(settings.get("detect_file_dialogs", True)),
                )
                self._on_probe(target, cx, cy)
                self._stop_event.wait(poll_ms / 1000.0)
        finally:
            self._detector.close()
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
