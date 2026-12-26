"""Build ZeroClick standalone Windows executable using PyInstaller."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    # Ensure icon exists
    if not (ROOT / "assets" / "zeroclick.ico").exists():
        subprocess.check_call([sys.executable, str(ROOT / "generate_icon.py")])

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name", "ZeroClick",
        "--icon", str(ROOT / "assets" / "zeroclick.ico"),
        "--version-file", str(ROOT / "version_info.txt"),
        "--manifest", str(ROOT / "app.manifest"),
        "--add-data", f"{ROOT / 'assets'};assets",
        # Exclude massive QtWebEngine modules we don't use (keeps exe lean & fast!)
        "--exclude-module", "PySide6.QtWebEngineCore",
        "--exclude-module", "PySide6.QtWebEngineWidgets",
        "--exclude-module", "PySide6.QtWebEngineQuick",
        "--exclude-module", "PySide6.Qt3DCore",
        "--exclude-module", "PySide6.Qt3DRender",
        "--exclude-module", "PySide6.QtCharts",
        "--exclude-module", "PySide6.QtDataVisualization",
        "--exclude-module", "PySide6.QtQml",
        "--exclude-module", "PySide6.QtQuick",
        "--exclude-module", "PySide6.QtDesigner",
        # Hidden imports needed by dynamic previewers / COM / Pygments
        "--hidden-import", "comtypes.stream",
        "--hidden-import", "comtypes.gen",
        "--hidden-import", "comtypes.gen.UIAutomationClient",
        "--hidden-import", "comtypes.gen.stdole",
        "--collect-submodules", "comtypes.gen",
        "--collect-data", "comtypes.gen",
        "--hidden-import", "win32com.client",
        "--hidden-import", "pythoncom",
        "--hidden-import", "pywintypes",
        "--hidden-import", "pygments.lexers",
        "--hidden-import", "pygments.styles",
        "--hidden-import", "pygments.formatters.html",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "py7zr",
        "--hidden-import", "docx",
        "--hidden-import", "openpyxl",
        "--hidden-import", "pptx",
        "--hidden-import", "mutagen",
        "--hidden-import", "pefile",
        "--collect-submodules", "pygments.lexers",
        "--collect-submodules", "pygments.styles",
        str(ROOT / "main.py"),
    ]

    print("Running PyInstaller build...")
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        print(f"Build FAILED with exit code {result.returncode}")
        return result.returncode

    exe_path = ROOT / "dist" / "ZeroClick.exe"
    if exe_path.exists():
        size_mb = exe_path.stat().st_size / (1024 * 1024)
        print(f"\nSUCCESS: Built {exe_path} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
