"""Musiqa pleerining "dvigateli": onlayn oqimni (app/stream.py, xotirada) ovoz kartasiga chiqaradi - QAudioSink."""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices, QtAudio

from app.downloader import watch_url
from app.errors import friendly
from app.paths import append_log
from app.stream import RATE, Decoder, Source, clients_for


def _format() -> QAudioFormat:
    f = QAudioFormat()
    f.setSampleRate(48000)
    f.setChannelCount(2)
    f.setSampleFormat(QAudioFormat.SampleFormat.Int16)
    return f


class StreamAudio(QObject):
    """Tarmoq va dekodlash fon oqimlarida; bu yerda faqat taymer bilan tayyor PCM kartaga uzatiladi.

    - load(): avval tez ochiladigan client, bo'lmasa keyingisi (stream.clients_for); hammasi xato bo'lsa - failed.
    - preload(): keyingi qo'shiq standart client bilan (sifatliroq) oldindan ochilib, boshi dekod qilinadi.
    - QAudioSink signallari ulanmaydi (PySide6: "Cannot call meta function") - holat taymerda o'qiladi.
    """
    state = Signal(dict)       # {t, d (soniya), paused} | {net: True} | {retry: True} | {nodev: True} (qurilma yo'q)
    ended = Signal()
    failed = Signal(str)

    TICK_MS = 100
    STATE_S = 0.5
    BUFFER = RATE              # kartaga oldindan 1 s: interfeys biroz band bo'lsa ham ovoz uzilmaydi
    START_BUF = RATE * 3 // 10     # boshlash uchun shuncha PCM yetarli
    REBUF = RATE * 2           # o'rtada ma'lumot tugab qolgan bo'lsa - shuncha yig'ilgach davom etadi
    STALL_S = 45.0             # na ovoz, na xato: osilib qolgan urinish tashlanadi
    SINK_STALL_S = 5.0         # karta ovozni olmayapti (masalan uyqudan keyin) - qayta ochiladi
    SINK_TRIES = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vid = ""
        self.want = False          # foydalanuvchi o'ynashini xohlayapti (pauza qilmagan)
        self.volume = 1.0
        self.src: Source | None = None
        self.dec: Decoder | None = None
        self.pre_vid = ""
        self._pre: tuple[Source, Decoder] | None = None
        self._url = ""
        self._plan: list[str] = []         # qolgan urinishlar (client'lar)
        self._sink = self._io = None
        self._dev_id = b""
        self._sink_fails = 0
        self._base = 0.0                   # karta ochilgan paytdagi joy (s)
        self._written = 0
        self._left = b""
        self._need = self.START_BUF        # > 0 - ma'lumot yig'ilishi kutilmoqda
        self._wait_t = self._prog_t = self._state_t = 0.0
        self._last_us = -1
        self._devices = None
        self.timer = QTimer(self)
        self.timer.setInterval(self.TICK_MS)
        self.timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ boshqaruv
    def load(self, vid: str, url: str | None = None, start: float = 0.0):
        pre = self._pre if vid == self.pre_vid else None
        if pre is not None:
            self._pre = None
        self.stop()
        if self._devices is None:
            self._devices = QMediaDevices(self)
            self._devices.audioOutputsChanged.connect(self._device_changed)
        self.vid, self.want = vid, True
        self._url = url or watch_url(vid)
        self._plan = list(clients_for(self._url))
        self._sink_fails = 0
        if pre is not None and pre[0].error is None and pre[1].error is None:
            self.src, self.dec = pre
        else:
            if pre is not None:
                self._close(pre)
            self.src = Source(self._url, self._plan.pop(0), vid)
        self._from(float(start))

    def preload(self, vid: str, url: str | None = None):
        """Keyingi qo'shiqni oldindan ochib qo'yish."""
        if not vid or vid in (self.vid, self.pre_vid) or self.src is None:
            return
        self._drop_pre()
        src = Source(url or watch_url(vid), "", vid)
        self.pre_vid, self._pre = vid, (src, Decoder(src))

    def play(self):
        if not self.vid:
            return
        self.want = True
        self._wait_t = self._prog_t = time.monotonic()
        if self._sink is not None:
            self._sink.resume()
        self._state_t = 0.0
        self.timer.start()

    def pause(self):
        self.want = False
        if self._sink is not None:
            self._sink.suspend()
        self._state_t = 0.0

    def seek(self, sec: float):
        if self.src is None:
            return
        d = self.src.duration
        self._from(max(0.0, min(float(sec), d - 1) if d > 1 else float(sec)))

    def set_volume(self, v: float):
        self.volume = max(0.0, min(1.0, v))
        if self._sink is not None:
            self._sink.setVolume(self.volume)

    def stop(self):
        self.timer.stop()
        self.vid = ""
        self.want = False
        self._close_sink()
        self._close((self.src, self.dec))
        self.src = self.dec = None
        self._base = 0.0
        self._drop_pre()

    release = stop             # xotirada hech narsa qolmaydi

    @property
    def playing(self) -> bool:
        return self.want and self._sink is not None and not self._need

    def position(self) -> float:
        """Haqiqatan eshittirilgan joy (s)."""
        if self._sink is None:
            return self._base
        return self._base + min(self._sink.processedUSecs() / 1e6, self._written / RATE)

    # ------------------------------------------------------------------ ichki
    @staticmethod
    def _close(pair):
        for x in pair:
            if x is not None:
                x.close()

    def _drop_pre(self):
        self.pre_vid = ""
        if self._pre is not None:
            pre, self._pre = self._pre, None
            self._close(pre)

    def _from(self, sec: float):
        """Shu manbadan sec soniyasidan boshlab (xotiradagi oqimdan) ijro."""
        self._close_sink()
        if self.dec is None or not self.dec.untouched(sec):
            if self.dec is not None:
                self.dec.close()
            self.dec = Decoder(self.src, sec)
        self._base = sec
        self._left = b""
        self._need = self.START_BUF
        self._wait_t = time.monotonic()
        self._state_t = 0.0
        self.timer.start()

    def _open_sink(self) -> bool:
        dev = QMediaDevices.defaultAudioOutput()
        if dev.isNull() or self._sink_fails >= self.SINK_TRIES:
            append_log(f"player: no audio output (null={dev.isNull()}, fails={self._sink_fails})")
            self._sink_fails = 0
            self.want = False
            self._state_t = float("inf")       # xabar ekranda qolsin (▶ yoki seek gacha boshqa holat yuborilmaydi)
            self.state.emit({"nodev": True})
            return False
        self._dev_id = bytes(dev.id())
        self._sink = QAudioSink(dev, _format(), self)
        self._sink.setBufferSize(self.BUFFER)
        self._sink.setVolume(self.volume)
        self._io = self._sink.start()
        self._written, self._last_us = 0, -1
        self._prog_t = time.monotonic()
        return True

    def _close_sink(self):
        if self._sink is not None:
            sink, self._sink, self._io = self._sink, None, None
            sink.stop()
            sink.deleteLater()

    def _device_changed(self):
        """Quloqchin ulandi/uzildi: yangi standart qurilmada o'sha joydan davom etadi."""
        if self._sink is not None and bytes(QMediaDevices.defaultAudioOutput().id()) != self._dev_id:
            self._sink_fails = 0
            self._from(self.position())

    def _tick(self):
        now = time.monotonic()
        if self.want:
            self._pump(now)
        if self.src is None or now - self._state_t < self.STATE_S:      # qo'shiq tugadi yoki almashdi
            return
        self._state_t = now
        if self.want and self._need:
            if self.src.net:
                self.state.emit({"net": True})
                return
            if now - self._wait_t < 1.5 or self.position() < 1:       # ochilayotganda pleer "Tayyorlanmoqda" deydi
                return
            self.state.emit({"retry": True})
            return
        if not self.want:
            self.timer.stop()              # pauzada bekorga ishlamaydi; play()/seek() qayta yoqadi
        self.state.emit({"t": self.position(), "d": self.src.duration, "paused": not self.want})

    def _pump(self, now: float):
        dec = self.dec
        done, buffered = dec.done, dec.buffered        # tartib muhim: done dan keyin yangi PCM kelmaydi
        if self._need:
            if self.src.net:
                self._wait_t = now
            if buffered < self._need and not done:
                if now - self._wait_t > self.STALL_S:
                    self._failover(TimeoutError("timed out: no audio data"))
                return
            if not buffered:
                self._finish(dec)
                return
            if self._sink is None and not self._open_sink():
                return
            self._need = 0
            self._prog_t = now             # yig'ilguncha karta jim turgan: bu "qotib qolgan" emas
            self._state_t = 0.0
        sink = self._sink
        free = max(0, sink.bytesFree()) & ~3
        if not self._left:
            self._left = dec.read(free)
        if self._left and free:
            n = max(0, self._io.write(self._left[:free])) if self._io is not None else 0
            self._written += n
            self._left = self._left[n:]
        us = sink.processedUSecs()
        if us != self._last_us:
            self._last_us, self._prog_t = us, now
            if us > 1_000_000:
                self._sink_fails = 0
        played = us / 1e6 >= self._written / RATE - 0.05
        if sink.error() not in (QtAudio.Error.NoError, QtAudio.Error.UnderrunError):
            self._reopen_sink(f"error {sink.error()}")
        elif not self._left and not dec.buffered and (played or now - self._prog_t > 1.0):
            if done:
                self._finish(dec)
            else:                          # tarmoq ulgurmadi: biroz yig'ilsin
                self._need, self._wait_t = self.REBUF, now
        elif now - self._prog_t > self.SINK_STALL_S:
            self._reopen_sink("stalled")

    def _reopen_sink(self, why: str):
        append_log(f"player: audio output {why}, reopening at {self.position():.0f}s")
        self._sink_fails += 1
        self._from(self.position())

    def _finish(self, dec: Decoder):
        """Hamma PCM eshittirildi: qo'shiq tugadi yoki manba o'rtada uzilgan."""
        if dec.error is not None:
            self._failover(dec.error)
            return
        self.want = False
        self.timer.stop()
        self._close_sink()
        self.ended.emit()

    def _failover(self, err: Exception):
        pos = self.position()
        client = self.src.client or "default"
        append_log(f"player: {self.vid} client={client} at {pos:.0f}s: {str(err)[:200]}")
        if not self._plan:
            self.stop()
            self.failed.emit(friendly(err))
            return
        self._close((self.src, self.dec))
        self.dec = None
        self.src = Source(self._url, self._plan.pop(0), self.vid)
        self._from(pos)
