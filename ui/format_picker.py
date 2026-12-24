"""Format tanlash: Video (sifat, konteyner) / Faqat audio (format, bitreyt) / Asl fayl."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QWidget

from app.i18n import t

from .widgets import label

HEIGHTS = [0, 2160, 1440, 1080, 720, 480, 360]
CONTAINERS = ["mp4", "mkv", "webm"]
AFMTS = ["mp3", "m4a", "opus", "flac", "wav"]
KBPS = [320, 256, 192, 128]


class FormatPicker(QWidget):
    changed = Signal()

    def __init__(self, settings, parent=None, compact: bool = False):
        super().__init__(parent)
        self.settings = settings
        self.mode = QComboBox()
        for key, val in (("fmt_video", "video"), ("fmt_audio", "audio"), ("fmt_original", "original")):
            self.mode.addItem(t(key), val)
        self.height_ = QComboBox()
        for h in HEIGHTS:
            self.height_.addItem(t("fmt_best") if h == 0 else f"{h}p", h)
        self.container = QComboBox()
        for c in CONTAINERS:
            self.container.addItem(c.upper(), c)
        self.afmt = QComboBox()
        for a in AFMTS:
            self.afmt.addItem(a.upper() + (f" ({t('fmt_lossless')})" if a in ("flac", "wav") else ""), a)
        self.kbps = QComboBox()
        for k in KBPS:
            self.kbps.addItem(f"{k} kbps", k)
        for cb in (self.mode, self.height_, self.container, self.afmt, self.kbps):
            cb.setMinimumWidth(0)
        self.mode.setToolTip(t("fmt_type"))
        self.height_.setToolTip(t("fmt_quality"))
        self.container.setToolTip(t("fmt_container"))
        self.afmt.setToolTip(t("fmt_container"))
        self.kbps.setToolTip(t("fmt_bitrate"))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if not compact:
            lay.addWidget(label(t("fmt_type") + ":", "Muted"))
        for w in (self.mode, self.height_, self.container, self.afmt, self.kbps):
            lay.addWidget(w)

        s = settings
        self._set(self.mode, s.get("fmt_mode"))
        self._set(self.height_, int(s.get("fmt_height")))
        self._set(self.container, s.get("fmt_container"))
        self._set(self.afmt, s.get("fmt_afmt"))
        self._set(self.kbps, int(s.get("fmt_kbps")))
        for cb in (self.mode, self.height_, self.container, self.afmt, self.kbps):
            cb.currentIndexChanged.connect(self._changed)
        self._update_visibility()

    @staticmethod
    def _set(cb: QComboBox, value):
        i = cb.findData(value)
        if i >= 0:
            cb.setCurrentIndex(i)

    def _changed(self, *_):
        s = self.settings
        s.set("fmt_mode", self.mode.currentData())
        s.set("fmt_height", int(self.height_.currentData()))
        s.set("fmt_container", self.container.currentData())
        s.set("fmt_afmt", self.afmt.currentData())
        s.set("fmt_kbps", int(self.kbps.currentData()))
        self._update_visibility()
        self.changed.emit()

    def _update_visibility(self):
        m = self.mode.currentData()
        self.height_.setVisible(m == "video")
        self.container.setVisible(m == "video")
        self.afmt.setVisible(m == "audio")
        self.kbps.setVisible(m == "audio" and self.afmt.currentData() not in ("flac", "wav"))

    def options(self) -> dict:
        return {"mode": self.mode.currentData(), "height": int(self.height_.currentData()),
                "container": self.container.currentData(), "afmt": self.afmt.currentData(),
                "kbps": int(self.kbps.currentData())}

    def describe(self) -> str:
        return describe(self.options())


def describe(o: dict) -> str:
    if o.get("mode") == "video":
        h = o.get("height") or 0
        return f"{t('fmt_video')} {('%dp' % h) if h else t('fmt_best')} {o.get('container', 'mp4').upper()}"
    if o.get("mode") == "audio":
        a = o.get("afmt", "mp3")
        return f"{a.upper()}" + ("" if a in ("flac", "wav") else f" {o.get('kbps', 320)} kbps")
    return t("fmt_original")
