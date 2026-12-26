"""Image, animated GIF/WebP, SVG, and exotic image (PSD/TIFF/ICO/TGA) previewer."""

from __future__ import annotations

import os

from PIL import ExifTags, Image
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageReader, QMovie, QPixmap
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_size

IMAGE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".cur",
    ".tif", ".tiff", ".svg", ".svgz", ".avif", ".heic", ".heif", ".jfif",
    ".pbm", ".pgm", ".ppm", ".tga", ".dds", ".psd", ".xbm", ".xpm",
    ".icns", ".pcx", ".jp2", ".j2k", ".qoi",
}


def _pil_to_qpixmap(img: Image.Image) -> QPixmap:
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    data = img.tobytes("raw", img.mode)
    fmt = QImage.Format.Format_RGBA8888 if img.mode == "RGBA" else QImage.Format.Format_RGB888
    qimg = QImage(data, img.width, img.height, img.width * (4 if img.mode == "RGBA" else 3), fmt).copy()
    return QPixmap.fromImage(qimg)


class ImagePreviewWidget(BasePreviewWidget):
    category_label = "Image"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._movie: QMovie | None = None
        self._orig_pixmap: QPixmap | None = None
        self._is_animated = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._stack = QStackedWidget(self)
        self._stack.setStyleSheet(f"background-color: {palette.bg_input};")

        # Page 0: Standard/animated label
        self._img_label = QLabel()
        self._img_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_label.setStyleSheet("background: transparent; padding: 8px;")
        self._stack.addWidget(self._img_label)

        # Page 1: SVG vector view
        self._svg_widget = QSvgWidget()
        self._svg_wrap = QScrollArea()
        self._svg_wrap.setWidgetResizable(True)
        self._svg_wrap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._svg_wrap.setStyleSheet("border: none; background: transparent;")
        self._svg_wrap.setWidget(self._svg_widget)
        self._stack.addWidget(self._svg_wrap)

        layout.addWidget(self._stack, 1)

        self._exif_bar = QLabel("")
        self._exif_bar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._exif_bar.setStyleSheet(
            f"background-color: {palette.bg_header}; color: {palette.text_muted}; "
            f"font-size: 8.5pt; padding: 5px 10px; border-top: 1px solid {palette.border};"
        )
        self._exif_bar.hide()
        layout.addWidget(self._exif_bar)

    def _fit_pixmap(self) -> None:
        if self._orig_pixmap is None or self._orig_pixmap.isNull():
            return
        avail = self._stack.size() - QSize(20, 20)
        if avail.width() < 64 or avail.height() < 64:
            avail = QSize(620, 420)
        scaled = self._orig_pixmap.scaled(
            avail,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._img_label.setPixmap(scaled)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._is_animated and self._stack.currentIndex() == 0:
            self._fit_pixmap()

    def _extract_exif_brief(self, path: str) -> str:
        if not self.settings.get("image_show_exif", True):
            return ""
        try:
            with Image.open(path) as im:
                exif = im.getexif()
                if not exif:
                    return ""
                tags = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
                parts = []
                cam = " ".join(str(tags.get(k, "")).strip() for k in ("Make", "Model")).strip()
                if cam:
                    parts.append(cam)
                dt = tags.get("DateTimeOriginal") or tags.get("DateTime")
                if dt:
                    parts.append(str(dt))
                return "  ·  ".join(parts[:3])
        except Exception:
            return ""

    def load_path(self, path: str) -> None:
        self.cleanup()
        ext = os.path.splitext(path)[1].lower()
        size_str = format_size(os.path.getsize(path)) if os.path.exists(path) else ""

        # Vector SVG
        if ext in (".svg", ".svgz"):
            self._stack.setCurrentIndex(1)
            self._svg_widget.load(path)
            self._exif_bar.hide()
            self.set_footer_summary(f"SVG Vector  ·  {size_str}")
            return

        self._stack.setCurrentIndex(0)

        # Animated GIF / WebP check
        if ext in (".gif", ".webp"):
            reader = QImageReader(path)
            if reader.supportsAnimation() and reader.imageCount() > 1:
                self._is_animated = True
                movie = QMovie(path)
                movie.setCacheMode(QMovie.CacheMode.CacheAll)
                self._movie = movie
                self._img_label.setMovie(movie)
                # Scale movie cleanly within popup viewport
                sz = reader.size()
                if sz.width() > 620 or sz.height() > 420:
                    movie.setScaledSize(sz.scaled(QSize(620, 420), Qt.AspectRatioMode.KeepAspectRatio))
                movie.start()
                self._exif_bar.hide()
                self.set_footer_summary(
                    f"Animated {ext.upper().lstrip('.')}  ·  {sz.width()}×{sz.height()}  ·  "
                    f"{reader.imageCount()} frames  ·  {size_str}"
                )
                return

        # Standard Qt reader with EXIF auto-transform
        self._is_animated = False
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        qimg = reader.read()
        mode_str = ""
        if not qimg.isNull():
            self._orig_pixmap = QPixmap.fromImage(qimg)
            w, h = qimg.width(), qimg.height()
        else:
            # Fallback to Pillow (handles PSD, TGA, DDS, TIFF variants, PCX, etc.)
            try:
                with Image.open(path) as pim:
                    mode_str = pim.mode
                    pim.thumbnail((2048, 2048))
                    self._orig_pixmap = _pil_to_qpixmap(pim)
                    w, h = pim.width, pim.height
            except Exception as exc:
                self._orig_pixmap = None
                self._img_label.setText(f"Could not decode image:\n{exc}")
                self._exif_bar.hide()
                self.set_footer_summary(f"{ext.upper().lstrip('.')}  ·  {size_str}")
                return

        self._fit_pixmap()
        exif_info = self._extract_exif_brief(path)
        if exif_info:
            self._exif_bar.setText(exif_info)
            self._exif_bar.show()
        else:
            self._exif_bar.hide()

        parts = [ext.upper().lstrip("."), f"{w}×{h}"]
        if mode_str:
            parts.append(mode_str)
        parts.append(size_str)
        self.set_footer_summary("  ·  ".join(p for p in parts if p))

    def cleanup(self) -> None:
        if self._movie is not None:
            try:
                self._movie.stop()
                self._img_label.setMovie(None)
                self._movie.deleteLater()
            except Exception:
                pass
            self._movie = None
        self._orig_pixmap = None
        self._is_animated = False
