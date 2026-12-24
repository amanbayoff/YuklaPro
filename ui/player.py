"""Pastdagi pleer: qo'shiqni yuklamasdan onlayn tinglash (dvigateli - ui/stream_audio.py)."""
from __future__ import annotations

import json
from dataclasses import asdict

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QSlider, QStyle, QVBoxLayout, QWidget

from app.errors import friendly
from app.i18n import t
from app.media import Media
from app.models import Track
from app.paths import append_log

from . import icons
from .images import ImageLoader
from .scale import px, set_icon
from .theme import C
from .widgets import ElideLabel, button, draw_image, label, refresh_icon


def _fmt(ms: int) -> str:
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


class Cover(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.url = ""
        self.set_size(48)
        ImageLoader.instance().loaded.connect(self._loaded)

    def set_size(self, n: int):
        self.setFixedSize(n, n)
        self.update()

    def set_url(self, url):
        self.url = url
        self.update()

    def _loaded(self, u):
        if u == self.url:
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        draw_image(p, QRectF(0, 0, self.width(), self.height()), ImageLoader.instance().get(self.url),
                   self.width() * 0.17)


class SeekSlider(QSlider):
    """Vaqt chizig'i: chiziqning istalgan joyi bosilsa dastak o'sha yerga keladi (Qt'da faqat bir qadam siljiydi)."""

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            h = self.style().pixelMetric(QStyle.PixelMetric.PM_SliderLength, None, self)
            self.setSliderPosition(QStyle.sliderValueFromPosition(
                self.minimum(), self.maximum(), int(e.position().x()) - h // 2, self.width() - h))
        super().mousePressEvent(e)


class MiniPlayer(QFrame):
    playing_changed = Signal(str)  # video_id yoki ""
    engine_factory = None          # testlar uchun: soxta dvigatel (StreamAudio o'rniga)
    artist_requested = Signal(str, str)
    download_requested = Signal()  # "Yuklab olish" tugmasi: hozirgi qo'shiq
    state_changed = Signal()       # o'ynash/pauza yoki qo'shiq o'zgardi (tray menyusi, mini-pleer oynasi)
    PRELOAD_S = 30                 # qo'shiq tugashiga shuncha qolganda keyingisi tayyorlanadi
    MAX_SKIPS = 5                  # ketma-ket shuncha qo'shiq ochilmasa, keyingisiga o'tilmaydi

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setObjectName("Player")
        self.settings = settings
        self.queue: list[Track] = []
        self.current: Track | None = None
        self._req = 0
        self._seeking = False
        self._start = 0            # ▶ shu soniyadan ochadi (tiklangan, xotirasi bo'shatilgan yoki xato bergan qo'shiq)
        self._failed_n = 0         # ketma-ket ochilmagan qo'shiqlar
        self._preloaded = ""

        self.cover = Cover()
        from .spinner import Spinner
        self.spin = Spinner(30, 3, self.cover)     # qo'shiq ochilayotganda / qayta ulanayotganda muqova ustida
        self.spin.move(9, 9)
        self.title = ElideLabel(t("player_idle"), "H3")
        self.sub = ElideLabel("", "Muted")
        self.btn_prev = button("", "Icon", "prev")
        self.btn_play = button("", "Play", "play")
        self.btn_next = button("", "Icon", "next")
        for b, key in ((self.btn_prev, "mini_prev"), (self.btn_play, "mini_play"), (self.btn_next, "mini_next")):
            set_icon(b, 20)
            b.setToolTip(t(key))
            b.setAccessibleName(t(key))
        self.pos = SeekSlider(Qt.Orientation.Horizontal)
        self.pos.setRange(0, 0)
        self.time = label("0:00 / 0:00", "Small")
        self.btn_dl = button(t("player_download"), "Primary", "download", t("player_download"))
        self.btn_dl.setAccessibleName(t("player_download"))
        self.vol_icon = label()
        self.vol = QSlider(Qt.Orientation.Horizontal)
        self.vol.setRange(0, 100)
        self.vol.setValue(int(settings.get("volume")))
        self.vol.setAccessibleName(t("player_volume"))
        self.vol.setToolTip(t("player_volume"))

        info = QVBoxLayout()
        info.setSpacing(1)
        info.addStretch(1)
        info.addWidget(self.title)
        info.addWidget(self.sub)
        info.addStretch(1)
        left = QHBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(self.cover)
        left.addLayout(info)
        leftw = QWidget()
        leftw.setLayout(left)
        self.leftw = leftw
        self.left_lay = left

        ctr = QHBoxLayout()
        self.ctr_lay = ctr
        ctr.addWidget(self.btn_prev)
        ctr.addWidget(self.btn_play)
        ctr.addWidget(self.btn_next)
        ctr.addWidget(self.pos, 1)
        ctr.addWidget(self.time)

        lay = QHBoxLayout(self)
        self.lay = lay
        lay.addWidget(leftw)
        lay.addLayout(ctr, 1)
        vl = QHBoxLayout()
        self.vol_lay = vl
        vl.addWidget(self.vol_icon)
        vl.addWidget(self.vol)
        lay.addLayout(vl)
        lay.addWidget(self.btn_dl)

        self.engine = None         # birinchi ijroda yaratiladi (_engine)
        self._playing = False
        self._dur = 0
        self.btn_play.clicked.connect(self.toggle)
        self.btn_next.clicked.connect(self.next)
        self.btn_prev.clicked.connect(self.prev)
        self.btn_dl.clicked.connect(self.download_requested)
        self.pos.sliderPressed.connect(lambda: setattr(self, "_seeking", True))
        self.pos.sliderReleased.connect(self._seek)
        self._seek_t = QTimer(self)        # klaviatura/g'ildirak: qadamlar tugagach bir marta o'tkaziladi
        self._seek_t.setSingleShot(True)
        self._seek_t.setInterval(250)
        self._seek_t.timeout.connect(lambda: self.pos.isSliderDown() or self._seek())
        self.pos.actionTriggered.connect(self._nudged)
        self.vol.valueChanged.connect(self._on_vol)
        self._update_buttons()

    def apply_scale(self):
        """Moslashuvchan oyna: muqova, kenglik va oraliqlar masshtab bilan; chap qism (nom) oyna torayganda
        qisqaradi (matn "…" bilan), boshqaruv tugmalari doim ko'rinadi."""
        cv = px(48)
        self.cover.set_size(cv)
        self.spin.set_size(px(30))
        self.spin.move((cv - self.spin.width()) // 2, (cv - self.spin.height()) // 2)
        self.lay.setContentsMargins(px(18), 0, px(18), 0)
        self.lay.setSpacing(px(18))
        self.left_lay.setSpacing(px(11))
        self.ctr_lay.setSpacing(px(8))
        self.vol_lay.setSpacing(px(6))
        self.vol_icon.setPixmap(icons.pixmap("volume", C["text2"], px(18)))
        self._fit()

    def _fit(self):
        """Oyna torayganda: nom qisqaradi, ovoz slayderi kichrayadi, "Yuklab olish" belgi bo'lib qoladi -
        hamma boshqaruv ko'rinib turadi."""
        w = self.width() or px(1280)
        self.leftw.setFixedWidth(max(px(150), min(px(320), int(w * 0.25))))
        self.vol.setFixedWidth(px(90) if w >= px(1100) else px(60))
        txt = " " + t("player_download") if w >= px(1000) else ""
        if self.btn_dl.text() != txt:
            self.btn_dl.setText(txt)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    login_hint = None   # MainWindow: YouTube hisobiga kirilmaganmi (xatoda maslahat ko'rsatiladi)

    def _engine(self):
        if self.engine is None:
            if self.engine_factory is not None:
                self.engine = self.engine_factory(self)
            else:
                from .stream_audio import StreamAudio     # QtMultimedia faqat kerak bo'lganda yuklanadi
                self.engine = StreamAudio(self)
            self.engine.set_volume(self.vol.value() / 100)
            self.engine.state.connect(self._on_state)
            self.engine.ended.connect(self._on_ended)
            self.engine.failed.connect(self._on_failed)
        return self.engine

    # ---------------------------------------------------------------- API
    def play_track(self, tr: Track, queue: list[Track] | None = None, start: int = 0):
        if queue is not None:
            # rasmlar o'tkaziladi; takrorlar bitta bo'ladi (aks holda _neighbour aylanib qoladi)
            self.queue = list({x.video_id: x for x in queue if getattr(x, "kind", "") != "image"}.values())
        self.current = tr
        self._start = start
        self._drop_nudge()
        self._req += 1
        self._playing = True               # tugma darhol "pauza" ko'rinadi; holat dvigateldan keladi
        self._dur = 0
        self._preloaded = ""
        self.title.setText(tr.title)
        self.sub.setText(t("player_loading"))
        self.spin.start()
        self.cover.set_url(tr.thumb)
        self.pos.setRange(0, 0)
        self.time.setText("0:00 / 0:00")
        self.playing_changed.emit(tr.video_id)
        try:
            self._engine().load(tr.video_id, getattr(tr, "url", None), start)
        except Exception as e:  # noqa: BLE001 - ovoz tizimi (QtMultimedia) ishga tushmadi
            self._playing = False
            self.spin.stop()
            self.sub.setText(t("player_err", e=friendly(e)))
        self._update_buttons()
        self.save_state()

    @property
    def is_playing(self) -> bool:
        return self._playing

    def display(self) -> tuple[str, str]:
        """Hozir ko'rsatilayotgan qo'shiq (nom, ijrochi) - tray va mini-pleer oynasi uchun."""
        if self.current is not None:
            return self.current.title, self.current.artist_text
        return "", ""

    def has_media(self) -> bool:
        return self.current is not None

    def toggle(self):
        """Pleerdagi ▶/⏸ (shuningdek media tugmalar va tray menyusi)."""
        if not self.current:
            return
        if self._playing:
            self.pause()
        else:
            self.resume()

    def resume(self):
        if not self.current or self._playing:
            return
        if self.engine is None or not self.engine.vid:     # to'xtatilgan yoki tiklangan - qaytadan ochiladi
            self.play_track(self.current, start=self._start)
            return
        self.engine.play()
        self._playing = True
        self._update_buttons()

    def pause(self):
        if self.engine is not None and self._playing:
            self.engine.pause()
            self.spin.stop()
            self._playing = False
            self._update_buttons()

    def _neighbour(self, step):
        if not self.current or not self.queue:
            return None
        ids = [x.video_id for x in self.queue]
        try:
            i = ids.index(self.current.video_id)
        except ValueError:
            return self.queue[0]
        j = i + step
        return self.queue[j] if 0 <= j < len(self.queue) else None

    def next(self):
        nx = self._neighbour(1)
        if nx:
            self.play_track(nx)

    def prev(self):
        if self.engine is not None and self.engine.vid and self.pos.value() > 4:
            self.engine.seek(0)
            return
        pv = self._neighbour(-1)
        if pv:
            self.play_track(pv)

    def stop(self):
        if self.engine is not None:
            self.engine.stop()
        self._start = 0
        self._drop_nudge()
        self._req += 1             # xatodan keyin kutilayotgan "keyingisiga o'tish" ham bekor
        self.spin.stop()
        self._playing = False
        self._update_buttons()

    def release(self) -> bool:
        """Fonda uzoq pauzada: xotiradagi oqim bo'shatiladi. ▶ bosilsa o'sha joydan ochiladi."""
        if self._playing or self.engine is None or not self.engine.vid:
            return False
        if self.current and self._dur:
            self._start = int(self.pos.value())
        self.engine.release()
        self.save_state()
        return True

    # ---------------------------------------------------------------- oxirgi qo'shiqni eslab qolish
    _TRACK_FIELDS = ("video_id", "title", "artists", "artist_ids", "album", "album_id", "thumb", "cover", "duration",
                     "is_video", "source", "url", "base", "kind", "extractor", "uploader")    # url.. - faqat Media

    def _track_dict(self, tr: Track) -> dict:
        d = asdict(tr)
        return {k: d[k] for k in self._TRACK_FIELDS if k in d}

    def save_state(self):
        if not self.current:
            return
        pos = int(self.pos.value()) if self._dur else self._start
        q = self.queue[:300]
        self.settings.set("last_track", json.dumps({
            "track": self._track_dict(self.current), "pos": pos,
            "queue": [self._track_dict(x) for x in q]}, ensure_ascii=False))

    def restore_state(self) -> bool:
        """Dastur ochilganda: oxirgi qo'shiq pleerda turadi (o'zi yoqilmaydi), ▶ - o'sha joydan."""
        try:
            data = json.loads(self.settings.get("last_track") or "null")
            if not isinstance(data, dict):
                return False
            tr, *queue = [(Media if x.get("url") else Track)(**x) for x in (data["track"], *(data.get("queue") or []))]
            pos = max(0, int(data.get("pos") or 0))
        except (ValueError, TypeError, KeyError, AttributeError):
            return False
        self.current, self.queue, self._start = tr, queue, pos
        self.title.setText(tr.title)
        self.sub.setText(tr.artist_text)
        self.cover.set_url(tr.thumb)
        self.time.setText(f"{_fmt(pos * 1000)} / {tr.duration or '0:00'}")
        self._playing = False
        self._update_buttons()
        return True

    # ---------------------------------------------------------------- hodisalar
    def _on_state(self, st: dict):
        if not self.current:
            return
        if st.get("net") or st.get("retry"):
            self.sub.setText(t("player_net") if st.get("net") else t("player_retry"))
            self.spin.start()
            return
        playing = self.engine.want
        if not playing or st["t"] > 0:
            self.spin.stop()
        if playing != self._playing:
            self._playing = playing
            self._update_buttons()
        if st.get("nodev"):
            self.sub.setText(t("player_nodev"))
            return
        if playing and st["t"] > self._start:
            self._failed_n = 0
        self.sub.setText(self.current.artist_text)
        d = int(st["d"])
        if d != self._dur and d > 0:
            self._dur = d
            self.pos.setRange(0, d)
        pos = int(st["t"])
        if not self._seeking:
            self.pos.setValue(pos)
        self.time.setText(f"{_fmt(pos * 1000)} / {_fmt(self._dur * 1000)}")
        # keyingi qo'shiq oldindan tayyorlanadi (qo'shiqlar orasida pauza bo'lmasin)
        nx = self._neighbour(1)
        if (nx is not None and self._dur and self._dur - pos < self.PRELOAD_S and playing
                and self._preloaded != nx.video_id):
            self._preloaded = nx.video_id
            self.engine.preload(nx.video_id, getattr(nx, "url", None))

    def _on_ended(self):
        self._playing = False
        if self._neighbour(1) is not None:
            self.next()
        else:
            self.stop()
            self.pos.setValue(0)

    def _on_failed(self, why: str):
        append_log(f"music player failed: {why} | {self.current.video_id if self.current else ''}")
        self._playing = False
        if self._dur:
            self._start = int(self.pos.value())     # ▶ to'xtagan joydan qayta ochadi
        self._failed_n += 1
        skip = self._neighbour(1) is not None and self._failed_n < self.MAX_SKIPS
        self.spin.stop()
        msg = t("player_err", e=why)
        if self.login_hint is not None and self.login_hint():
            msg += " " + t("player_login_hint")     # hisobsiz YouTube "bot" deb gumon qilishi mumkin
        if skip:
            msg += " " + t("player_skip_next")
        self.sub.setText(msg)
        self.sub.setToolTip(msg)
        self._update_buttons()
        if skip:
            req = self._req
            QTimer.singleShot(1500, self, lambda: req == self._req and not self._playing and self.next())
        else:
            self._failed_n = 0         # foydalanuvchi yana ▶ bossa, hisob boshidan

    def _nudged(self, _action):
        if not self.pos.isSliderDown():
            self._seeking = True
            self._seek_t.start()

    def _drop_nudge(self):
        """Qo'shiq almashdi yoki to'xtadi: kutilayotgan strelka surishi yangisiga qo'llanmasin."""
        if self._seek_t.isActive():
            self._seek_t.stop()
            self._seeking = self.pos.isSliderDown()

    def _seek(self):
        self._seek_t.stop()
        self._seeking = False
        if self.engine is not None and self.engine.vid:
            self.engine.seek(self.pos.value())
        else:
            self._start = self.pos.value()

    def _on_vol(self, v):
        if self.engine is not None:
            self.engine.set_volume(v / 100)
        self.settings.set("volume", int(v))

    def _update_buttons(self):
        playing = self.is_playing
        self.btn_play.setProperty("icon_name", "pause" if playing else "play")
        refresh_icon(self.btn_play)
        self.btn_next.setEnabled(self._neighbour(1) is not None)
        self.btn_prev.setEnabled(self.current is not None)
        self.btn_dl.setEnabled(self.current is not None)
        self.state_changed.emit()

    def refresh_theme(self):
        self.vol_icon.setPixmap(icons.pixmap("volume", C["text2"], px(18)))
        self._update_buttons()
