"""Video & Audio previewers powered by Qt6 Multimedia (built-in FFmpeg backend)."""

from __future__ import annotations

import math
import os
import random

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from zeroclick.previewers.base import BasePreviewWidget
from zeroclick.ui.theme import ThemePalette
from zeroclick.utils import format_duration, format_size

VIDEO_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".flv", ".wmv", ".m4v",
    ".3gp", ".3g2", ".ts", ".mts", ".m2ts", ".vob", ".ogv", ".mpg",
    ".mpeg", ".asf", ".rm", ".rmvb", ".divx", ".f4v", ".mxf", ".dv",
}

AUDIO_EXTENSIONS = {
    ".mp3", ".wav", ".flac", ".ogg", ".opus", ".aac", ".m4a", ".wma",
    ".aiff", ".aif", ".amr", ".mid", ".midi", ".ape", ".wv", ".mka",
    ".ac3", ".dts", ".mp2", ".caf",
}


class _VisualizerWidget(QWidget):
    """Lightweight animated audio bars shown during audio playback."""

    def __init__(self, accent: str, muted: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(110)
        self._accent = QColor(accent)
        self._muted = QColor(muted)
        self._muted.setAlpha(70)
        self._bars = 28
        self._levels = [0.15] * self._bars
        self._phase = 0.0
        self._playing = False
        self._timer = QTimer(self)
        self._timer.setInterval(55)
        self._timer.timeout.connect(self._tick)

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        if playing:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._levels = [max(0.08, v * 0.4) for v in self._levels]
            self.update()

    def _tick(self) -> None:
        self._phase += 0.24
        for i in range(self._bars):
            wave = 0.5 + 0.45 * math.sin(self._phase + i * 0.45)
            jitter = random.uniform(-0.18, 0.22)
            target = max(0.1, min(1.0, wave * (0.45 + 0.55 * abs(math.cos(self._phase * 0.6 + i * 0.22))) + jitter))
            self._levels[i] = self._levels[i] * 0.45 + target * 0.55
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        h = self.height()
        gap = 5
        bar_w = max(4.0, (w - gap * (self._bars + 1)) / self._bars)
        cy = h / 2.0
        for i, lvl in enumerate(self._levels):
            bh = max(6.0, lvl * (h - 24))
            x = gap + i * (bar_w + gap)
            y = cy - bh / 2.0
            color = QColor(self._accent) if self._playing else QColor(self._muted)
            color.setAlpha(int(120 + 135 * lvl) if self._playing else 90)
            p.setBrush(color)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(x, y, bar_w, bh, bar_w / 2.0, bar_w / 2.0)


class _BaseMediaWidget(BasePreviewWidget):
    """Shared transport controls and QtMultimedia lifecycle."""

    def __init__(self, settings: dict, palette: ThemePalette, is_video: bool, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, parent)
        self._is_video = is_video
        self._seeking = False
        self._file_size_str = ""
        self._meta_info = ""

        self._audio_output = QAudioOutput(self)
        vol = max(0, min(100, int(settings.get("media_volume", 75))))
        self._audio_output.setVolume(vol / 100.0)
        self._audio_output.setMuted(bool(settings.get("video_muted", False)) if is_video else False)

        self._player = QMediaPlayer(self)
        self._player.setAudioOutput(self._audio_output)

        if settings.get("video_loop", True) if is_video else False:
            self._player.setLoops(QMediaPlayer.Loops.Infinite)

        self._player.positionChanged.connect(self._on_position_changed)
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_state_changed)
        self._player.metaDataChanged.connect(self._on_metadata_changed)
        self._player.errorOccurred.connect(self._on_error)

    def _build_controls(self) -> QWidget:
        bar = QWidget()
        bar.setStyleSheet(
            f"background-color: {self.palette.bg_header}; "
            f"border-top: 1px solid {self.palette.border};"
        )
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(8)

        self._play_btn = QPushButton("⏸")
        self._play_btn.setFixedWidth(36)
        self._play_btn.setToolTip("Play / Pause (Space)")
        self._play_btn.clicked.connect(self.toggle_play)
        layout.addWidget(self._play_btn)

        self._time_cur = QLabel("00:00")
        self._time_cur.setStyleSheet(f"color: {self.palette.text_muted}; font-size: 8.5pt; border: none;")
        layout.addWidget(self._time_cur)

        self._seek = QSlider(Qt.Orientation.Horizontal)
        self._seek.setRange(0, 0)
        self._seek.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self._seek.sliderReleased.connect(self._commit_seek)
        self._seek.sliderMoved.connect(lambda pos: self._time_cur.setText(format_duration(pos)))
        layout.addWidget(self._seek, 1)

        self._time_tot = QLabel("00:00")
        self._time_tot.setStyleSheet(f"color: {self.palette.text_muted}; font-size: 8.5pt; border: none;")
        layout.addWidget(self._time_tot)

        self._mute_btn = QPushButton("🔇" if self._audio_output.isMuted() else "🔊")
        self._mute_btn.setFixedWidth(36)
        self._mute_btn.setToolTip("Mute / Unmute")
        self._mute_btn.clicked.connect(self._toggle_mute)
        layout.addWidget(self._mute_btn)

        self._vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(int(self._audio_output.volume() * 100))
        self._vol_slider.setFixedWidth(74)
        self._vol_slider.setToolTip("Volume")
        self._vol_slider.valueChanged.connect(self._on_volume_changed)
        layout.addWidget(self._vol_slider)

        return bar

    def toggle_play(self) -> None:
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        else:
            self._player.play()

    def _commit_seek(self) -> None:
        self._seeking = False
        self._player.setPosition(self._seek.value())

    def _toggle_mute(self) -> None:
        muted = not self._audio_output.isMuted()
        self._audio_output.setMuted(muted)
        self._mute_btn.setText("🔇" if muted else "🔊")

    def _on_volume_changed(self, value: int) -> None:
        self._audio_output.setVolume(value / 100.0)
        if value > 0 and self._audio_output.isMuted():
            self._audio_output.setMuted(False)
            self._mute_btn.setText("🔊")

    def _on_position_changed(self, pos: int) -> None:
        if not self._seeking:
            self._seek.setValue(pos)
            self._time_cur.setText(format_duration(pos))

    def _on_duration_changed(self, dur: int) -> None:
        self._seek.setRange(0, max(0, dur))
        self._time_tot.setText(format_duration(dur))
        self._update_summary(dur)

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        self._play_btn.setText("⏸" if is_playing else "▶")

    def _on_metadata_changed(self) -> None:
        self._update_summary(self._player.duration())

    def _update_summary(self, dur: int) -> None:
        parts = []
        md = self._player.metaData()
        res = md.value(QMediaMetaData.Key.Resolution)
        if res is not None and hasattr(res, "width") and res.width() > 0:
            parts.append(f"{res.width()}×{res.height()}")
        if dur > 0:
            parts.append(format_duration(dur))
        if self._file_size_str:
            parts.append(self._file_size_str)
        if self._meta_info:
            parts.append(self._meta_info)
        self.set_footer_summary("  ·  ".join(parts))

    def _on_error(self, _error, msg: str) -> None:
        self.set_footer_summary(f"Playback warning: {msg or 'Unsupported codec'}")

    def cleanup(self) -> None:
        try:
            self._player.stop()
            self._player.setSource(QUrl())
        except Exception:
            pass


class VideoPreviewWidget(_BaseMediaWidget):
    category_label = "Video"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, is_video=True, parent=parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._video_widget = QVideoWidget(self)
        self._video_widget.setStyleSheet("background-color: #000000;")
        self._player.setVideoOutput(self._video_widget)
        layout.addWidget(self._video_widget, 1)

        self._err_label = QLabel("")
        self._err_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._err_label.setWordWrap(True)
        self._err_label.setStyleSheet(f"color: {palette.warning}; padding: 14px; background: #000;")
        self._err_label.hide()
        layout.addWidget(self._err_label)

        layout.addWidget(self._build_controls())

    def load_path(self, path: str) -> None:
        self._err_label.hide()
        self._video_widget.show()
        try:
            self._file_size_str = format_size(os.path.getsize(path))
        except Exception:
            self._file_size_str = ""
        self._meta_info = os.path.splitext(path)[1].upper().lstrip(".")
        self.set_footer_summary(f"{self._meta_info}  ·  {self._file_size_str}  ·  Loading...")
        self._player.setSource(QUrl.fromLocalFile(path))
        if self.settings.get("video_autoplay", True):
            self._player.play()

    def _on_error(self, _error, msg: str) -> None:
        super()._on_error(_error, msg)
        self._video_widget.hide()
        self._err_label.setText(f"Could not play this video format.\n{msg or ''}".strip())
        self._err_label.show()


class AudioPreviewWidget(_BaseMediaWidget):
    category_label = "Audio"

    def __init__(self, settings: dict, palette: ThemePalette, parent: QWidget | None = None) -> None:
        super().__init__(settings, palette, is_video=False, parent=parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(24, 24, 24, 18)
        body_layout.setSpacing(10)

        self._title_lbl = QLabel("Audio Track")
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._title_lbl.setWordWrap(True)
        self._title_lbl.setStyleSheet(f"font-size: 14pt; font-weight: 700; color: {palette.text};")
        body_layout.addWidget(self._title_lbl)

        self._artist_lbl = QLabel("")
        self._artist_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._artist_lbl.setStyleSheet(f"font-size: 10pt; color: {palette.text_muted};")
        body_layout.addWidget(self._artist_lbl)

        self._tags_lbl = QLabel("")
        self._tags_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tags_lbl.setStyleSheet(f"font-size: 9pt; color: {palette.accent};")
        body_layout.addWidget(self._tags_lbl)

        self._viz = _VisualizerWidget(palette.accent, palette.text_muted, self)
        body_layout.addStretch(1)
        body_layout.addWidget(self._viz)
        body_layout.addStretch(1)

        layout.addWidget(body, 1)
        layout.addWidget(self._build_controls())

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        super()._on_state_changed(state)
        self._viz.set_playing(state == QMediaPlayer.PlaybackState.PlayingState)

    def _read_mutagen_tags(self, path: str) -> None:
        title = os.path.splitext(os.path.basename(path))[0]
        artist = ""
        details: list[str] = []
        try:
            import mutagen
            audio = mutagen.File(path, easy=True)
            if audio is not None:
                if audio.get("title"):
                    title = str(audio["title"][0])
                if audio.get("artist"):
                    artist = str(audio["artist"][0])
                if audio.get("album"):
                    details.append(str(audio["album"][0]))
            raw = mutagen.File(path)
            if raw is not None and hasattr(raw, "info") and raw.info is not None:
                br = getattr(raw.info, "bitrate", 0)
                sr = getattr(raw.info, "sample_rate", 0)
                if br:
                    details.append(f"{int(br / 1000)} kbps")
                if sr:
                    details.append(f"{sr / 1000:.1f} kHz")
        except Exception:
            pass
        self._title_lbl.setText(title)
        self._artist_lbl.setText(artist or os.path.basename(path))
        ext = os.path.splitext(path)[1].upper().lstrip(".")
        self._meta_info = ext
        if details:
            self._tags_lbl.setText("  ·  ".join([ext] + details))
        else:
            self._tags_lbl.setText(ext)

    def load_path(self, path: str) -> None:
        try:
            self._file_size_str = format_size(os.path.getsize(path))
        except Exception:
            self._file_size_str = ""
        self._read_mutagen_tags(path)
        self._player.setSource(QUrl.fromLocalFile(path))
        if self.settings.get("audio_autoplay", True):
            self._player.play()

    def cleanup(self) -> None:
        self._viz.set_playing(False)
        super().cleanup()
