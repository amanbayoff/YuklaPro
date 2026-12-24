"""Onlayn pleer dvigateli (app/stream.py, ui/stream_audio.py): soxta yt-dlp tahlili, lokal HTTP server, haqiqiy ffmpeg va
soxta ovoz kartasi. Internet va ovoz qurilmasi kerak emas. Ovoz chastotasi vaqtga bog'liq (300 + 10*t Hz): kartaga
aynan qo'shiqning qaysi joyi yozilganini tekshirish uchun."""
import array
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QCoreApplication, QObject, Signal  # noqa: E402
from PySide6.QtMultimedia import QtAudio  # noqa: E402

import yt_dlp  # noqa: E402

from app import cookies, downloader, stream  # noqa: E402
from ui import stream_audio  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])
RATE = stream.RATE
DUR = 60


# ---------------------------------------------------------------- soxta muhit
class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        n = self.server.net
        name, _, query = self.path[1:].partition("?")
        rng = self.headers.get("Range") or ""
        n.reqs.append((query, rng))
        if n.down:
            self.close_connection = True
            return
        if n.deny(query, rng):
            self.send_response(403)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        with open(os.path.join(n.dir, name), "rb") as f:
            data = f.read()
        a, b = 0, len(data)
        m = re.match(r"bytes=(\d+)-(\d*)", rng)
        if m and n.ranges:
            a, b = int(m[1]), min(int(m[2]) + 1 if m[2] else b, b)
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {a}-{b - 1}/{len(data)}")
        else:
            self.send_response(200)
        if n.ranges:
            self.send_header("Content-Length", str(b - a))
        else:                                    # hajmi ham aytilmaydi
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        try:
            while a < b:
                part = data[a:min(a + 16384, b)]
                if n.down or (n.cut is not None and n.sent + len(part) > n.cut):
                    n.cut = None
                    self.close_connection = True
                    return
                self.wfile.write(part)
                a += len(part)
                n.sent += len(part)
                if n.bps:
                    time.sleep(len(part) / n.bps)
        except OSError:
            self.close_connection = True


class Net:
    """Server va yt-dlp tahlilini boshqarish."""

    def __init__(self, d):
        self.dir = d
        self.reset()

    def reset(self):
        self.down, self.ranges, self.cut, self.sent, self.bps = False, True, None, 0, 0
        self.deny = lambda query, rng: False
        self.reqs, self.calls, self.errors, self.files, self.available_at = [], [], {}, {}, 0


class Sink:
    """QAudioSink o'rniga: yozilgan PCM saqlanadi, vaqt speed marta tez o'tadi. error() - haqiqiy QtAudio.Error."""
    speed, err, frozen, null, dev, made = 8.0, QtAudio.Error.NoError, False, False, b"d1", 0

    def __init__(self, dev, fmt, parent=None):
        Sink.made += 1
        Sink.last = self
        self.data, self.size, self.run, self.t, self.done, self.vol = bytearray(), 0, False, 0.0, 0.0, None

    def _adv(self):
        now = time.monotonic()
        if self.run and not Sink.frozen:
            self.done = min(len(self.data), self.done + (now - self.t) * RATE * Sink.speed)
        self.t = now

    def start(self):
        self.t, self.run = time.monotonic(), True
        return self

    def write(self, b):
        self._adv()
        self.data += b
        return len(b)

    def bytesFree(self):
        self._adv()
        return max(0, int(self.size - (len(self.data) - self.done)))

    def processedUSecs(self):
        self._adv()
        return int(self.done / RATE * 1e6)

    def suspend(self):
        self._adv()
        self.run = False

    stop = suspend

    def resume(self):
        self._adv()
        self.run = True

    def setBufferSize(self, n):
        self.size = n

    def setVolume(self, v):
        self.vol = v

    def error(self):
        return Sink.err

    def deleteLater(self):
        pass


class Devices(QObject):
    audioOutputsChanged = Signal()

    class _Dev:
        def isNull(self):
            return Sink.null

        def id(self):
            return Sink.dev

    @staticmethod
    def defaultAudioOutput():
        return Devices._Dev()


@pytest.fixture(scope="module")
def media(tmp_path_factory):
    d = tmp_path_factory.mktemp("oqim")
    ff = downloader._ffmpeg()

    def make(name, dur, *args, src="sin(2*PI*(300*t+5*t*t))*0.5"):
        subprocess.run([ff, "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={src}:s=48000:d={dur}", *args,
                        str(d / name)], check=True)
    make("a.mp4", DUR, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart")
    make("tail.mp4", DUR, "-c:a", "aac", "-b:a", "192k")                 # indeks (moov) fayl oxirida
    make("a.webm", DUR, "-c:a", "libopus", "-b:a", "128k")
    make("short.webm", 4, "-c:a", "libopus")
    make("a.m3u8", DUR, "-c:a", "aac", "-hls_time", "10", "-hls_list_size", "0")
    return str(d)


@pytest.fixture(scope="module")
def server(media):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.daemon_threads = True
    srv.net = Net(media)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def net(server, monkeypatch, tmp_path):
    n = server.net
    n.reset()
    n.procs, n.log = [], []
    base = f"http://127.0.0.1:{server.server_port}/"
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setenv("APPDATA", str(tmp_path / "a"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "l"))

    def extract(self, url, download=True, **kw):
        assert download is False
        client = (self.params.get("extractor_args") or {}).get("youtube", {}).get("player_client", [""])[0]
        vid = re.split(r"[=/]", url)[-1]
        n.calls.append((vid, client))
        if n.down:
            raise yt_dlp.utils.DownloadError("Unable to download webpage: [Errno 111] Connection refused")
        if client in n.errors:
            raise yt_dlp.utils.DownloadError(n.errors[client])
        f = n.files.get(vid) or ("a.mp4" if client == "android" else "a.webm")
        return {"id": vid, "url": f"{base}{f}?{client}.{len(n.calls)}", "duration": 4 if f == "short.webm" else DUR,
                "protocol": "m3u8_native" if f.endswith("m3u8") else "https", "format_id": f, "http_headers": {},
                "available_at": n.available_at}
    monkeypatch.setattr(yt_dlp.YoutubeDL, "extract_info", extract)
    monkeypatch.setattr(downloader, "net_available", lambda *a, **k: not n.down)

    class Popen(subprocess.Popen):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            n.procs.append(self)
    monkeypatch.setattr(stream.subprocess, "Popen", Popen)
    monkeypatch.setattr(stream_audio, "QAudioSink", Sink)
    monkeypatch.setattr(stream_audio, "QMediaDevices", Devices)
    monkeypatch.setattr(stream_audio, "append_log", n.log.append)
    Sink.speed, Sink.err, Sink.frozen, Sink.null, Sink.dev, Sink.made = 8.0, QtAudio.Error.NoError, False, False, b"d1", 0
    return n


@pytest.fixture
def player(net):
    p = stream_audio.StreamAudio()
    p.states, p.events = [], []
    p.state.connect(p.states.append)
    p.ended.connect(lambda: p.events.append("ended"))
    p.failed.connect(lambda e: p.events.append("failed"))
    yield p
    p.stop()
    assert wait(lambda: alive(net) == 0, 5), "ffmpeg jarayoni qolib ketdi"


def wait(cond, timeout=15.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _app.processEvents()
        if cond():
            return True
        time.sleep(0.003)
    return bool(cond())


def pump(sec):
    wait(lambda: False, sec)


def alive(net):
    return sum(p.poll() is None for p in net.procs)


def heard(sec=0.1):
    """Kartaga yozilgan ovozning sec-soniyasi - qo'shiqning qaysi soniyasi (chastotadan)."""
    assert wait(lambda: len(Sink.last.data) >= int((sec + 0.4) * RATE))
    a = array.array("h", bytes(Sink.last.data[int(sec * 48000) * 4:int((sec + 0.4) * 48000) * 4]))[::2]
    ups = sum(1 for i in range(1, len(a)) if a[i - 1] < 0 <= a[i])
    return (ups / 0.4 - 300) / 10 - 0.2 - sec


# ---------------------------------------------------------------- oddiy ijro
def test_play_pause_seek_end(player, net):
    t0 = time.monotonic()
    player.load("v1")
    assert time.monotonic() - t0 < 0.5                          # interfeys kutmaydi
    assert wait(lambda: player.playing) and net.calls == [("v1", "android")]
    assert abs(heard()) < 0.6
    assert wait(lambda: player.position() > 3)
    assert player.states[-1]["d"] == DUR and player.states[-1]["paused"] is False
    player.pause()
    pos = player.position()
    pump(0.4)
    assert player.position() == pos and not player.playing and not player.timer.isActive()
    assert player.states[-1]["paused"] is True
    player.play()
    assert wait(lambda: player.position() > pos + 1)
    assert wait(lambda: len(player.src.blocks) * stream.BLOCK >= (player.src.size or 1e12))
    n = len(net.reqs)
    for sec in (45, 10):                                        # xotiradan, tarmoqsiz
        player.seek(sec)
        assert wait(lambda: player.playing) and abs(heard() - sec) < 0.6 and player.position() >= sec
    assert len(net.reqs) == n
    assert wait(lambda: alive(net) <= 1)
    player.pause()
    player.seek(30)
    assert wait(lambda: player.states[-1] == {"t": 30.0, "d": float(DUR), "paused": True})
    player.set_volume(0.3)
    player.play()
    assert wait(lambda: player.playing) and abs(heard() - 30) < 0.6 and Sink.last.vol == 0.3
    player.seek(500)                                            # oxiridan nari emas
    assert wait(lambda: player.events) and player.events == ["ended"]


def test_whole_song_is_played(player, net):
    net.files["s"] = "short.webm"
    player.load("s")
    assert wait(lambda: player.events) and player.events == ["ended"]
    assert abs(len(Sink.last.data) / RATE - 4) < 0.1


def test_pcm_buffer_is_limited(net, monkeypatch):
    monkeypatch.setattr(stream, "PCM_MAX", 2 * RATE)
    src = stream.Source("https://youtu.be/x", "android", "x")
    dec = stream.Decoder(src)
    assert wait(lambda: dec.buffered >= stream.PCM_MAX)
    pump(0.3)
    assert dec.buffered < stream.PCM_MAX + stream.BLOCK * 2 and alive(net) == 1      # ffmpeg kutib turadi
    dec.close()
    src.close()
    assert wait(lambda: alive(net) == 0) and not src.blocks


def test_preload_starts_at_once_and_switch_drops_it(player, net):
    player.load("v1")
    assert wait(lambda: player.playing)
    player.preload("v2")
    assert wait(lambda: player._pre[1].buffered > RATE) and net.calls[-1] == ("v2", "")   # standart client (sifatli)
    n = len(net.calls), len(net.procs)
    player.load("v2")
    assert wait(lambda: player.playing) and abs(heard()) < 0.6
    assert (len(net.calls), len(net.procs)) == n                # qayta ochilmadi va qayta dekod qilinmadi
    player.preload("v3")
    pre = player._pre
    player.load("v4")                                           # foydalanuvchi boshqasini tanladi
    assert pre[0].closed and pre[1].closed and player.pre_vid == ""
    assert wait(lambda: player.playing) and wait(lambda: alive(net) <= 1)


def test_rapid_switching_plays_only_last(player, net):
    for i in range(12):
        player.load(f"q{i}")
        pump(0.02 if i % 3 else 0.12)
    assert wait(lambda: player.playing) and player.vid == "q11" and abs(heard()) < 0.6
    for i in range(10):
        player.seek(i * 5)
        pump(0.02)
    assert wait(lambda: player.playing) and abs(heard() - 45) < 0.6 and not player.events
    assert wait(lambda: alive(net) <= 1)


# ---------------------------------------------------------------- xatolar
def test_next_client_when_first_fails(player, net):
    net.errors["android"] = "ERROR: Video unavailable"
    player.load("v")
    assert wait(lambda: player.playing) and net.calls == [("v", "android"), ("v", "")]


def test_all_clients_fail_once(player, net):
    net.errors.update({"android": "ERROR: Video unavailable", "": "ERROR: Video unavailable"})
    player.load("v")
    assert wait(lambda: player.events) and player.vid == "" and len(net.calls) == 3
    pump(0.4)
    assert player.events == ["failed"]


def test_waits_until_url_is_available(player, net):
    """YouTube yangi havolaga bir necha soniya 403 qaytaradi: boshqa client emas, kutib qayta urinish."""
    until = net.available_at = time.time() + 1
    net.deny = lambda q, r: time.time() < until
    player.load("v")
    assert wait(lambda: player.playing) and len(net.calls) == 1


def test_connection_cut_continues_same_place(player, net):
    net.cut = 500_000
    player.load("v")
    assert wait(lambda: player.src.size and len(player.src.blocks) * stream.BLOCK >= player.src.size)
    assert len(net.calls) == 1 and net.reqs[-1][1] != net.reqs[0][1]
    player.seek(50)
    assert wait(lambda: player.playing) and abs(heard() - 50) < 0.6


def test_expired_url_refreshed_then_other_client_from_same_place(player, net, monkeypatch):
    monkeypatch.setattr(stream, "REQ_BLOCKS", 4)
    net.deny = lambda q, r: q == "android.1" and not r.startswith("bytes=0-")
    player.load("v")                                            # eskirgan havola: shu client yangisini oladi
    assert wait(lambda: player.src and player.src.size and len(player.src.blocks) * stream.BLOCK >= player.src.size)
    assert net.calls == [("v", "android")] * 2 and not net.log
    net.calls.clear()
    net.deny = lambda q, r: q.startswith("android") and int(r[6:].split("-")[0]) >= 500_000
    player.load("w")                                            # yangisi ham bermaydi: keyingi client, o'sha joydan
    assert wait(lambda: net.log, 30)
    pos = player._base
    assert wait(lambda: player.playing) and pos > 5 and abs(heard() - pos) < 0.6
    assert net.calls[-1] == ("w", "") and not player.events


def test_offline_waits_and_recovers(player, net):
    net.down = True
    player.load("v")
    assert wait(lambda: {"net": True} in player.states)
    net.down = False
    assert wait(lambda: player.playing) and not player.events and {c for _v, c in net.calls} == {"android"}


def test_offline_in_the_middle(player, net):
    net.bps = 150_000
    player.load("v")
    assert wait(lambda: player.playing)
    pump(0.3)
    net.down = True
    k = len(player.states)
    assert wait(lambda: {"net": True} in player.states[k:], 30)
    pos = player.position()
    net.down, net.bps = False, 0
    assert wait(lambda: player.playing and player.position() > pos + 1)
    assert len(net.calls) == 1 and not player.events and abs(heard(int(pos) + 1)) < 0.6


def test_offline_waiting_does_not_use_up_retries(net, monkeypatch):
    """Internet uzoq yo'q edi, qaytgandan keyingi birinchi so'rov ham uzilsa - bu hali oxirgi urinish emas."""
    src = stream.Source.__new__(stream.Source)
    src.cond, src.closed, src.net = threading.Condition(), False, False
    src._fails, src._net_since = 0, 0.0
    monkeypatch.setattr(src, "_sleep", lambda sec: None)
    e = ConnectionError("connection reset")
    net.down = True
    for _ in range(20):
        src._net_or_raise(e)
    net.down = False
    for _ in range(stream.MAX_FAILS):
        src._net_or_raise(e)
    with pytest.raises(ConnectionError):
        src._net_or_raise(e)


def test_offline_too_long_gives_up(player, net, monkeypatch):
    monkeypatch.setattr(stream, "NET_WAIT_S", 0.0)
    net.down = True
    player.load("v")
    assert wait(lambda: player.events, 30) and player.events == ["failed"]


# ---------------------------------------------------------------- turli manbalar
@pytest.mark.parametrize("name", ["tail.mp4", "a.m3u8"])
def test_ffmpeg_opens_url_itself(player, net, name):
    """stdin'dan ochilmaydigan oqim (mp4 indeksi oxirida, m3u8): havolani ffmpeg o'zi ochadi."""
    net.files["m"] = name
    player.load("m")
    assert wait(lambda: player.playing) and abs(heard()) < 0.8 and len(net.calls) == 1
    player.seek(30)
    assert wait(lambda: player.playing) and (name == "a.m3u8" or abs(heard() - 30) < 0.8)


def test_server_without_range_and_size(player, net):
    net.ranges = False
    net.files["1"] = "short.webm"
    player.load("tiktok:1", url="https://www.tiktok.com/@x/video/1")
    assert wait(lambda: player.events) and player.events == ["ended"] and net.calls == [("1", "")]
    assert abs(len(Sink.last.data) / RATE - 4) < 0.1


# ---------------------------------------------------------------- ovoz qurilmasi
def test_device_change_continues(player, net):
    player.load("v")
    assert wait(lambda: player.position() > 3)
    player._devices.audioOutputsChanged.emit()                  # standart qurilma o'zgarmadi
    assert Sink.made == 1
    Sink.dev = b"d2"
    pos = player.position()
    player._devices.audioOutputsChanged.emit()
    assert wait(lambda: player.playing) and Sink.made == 2 and player.position() >= pos
    assert abs(heard() - player._base) < 0.6


def test_device_error_reopens_then_reports(player, net):
    player.load("v")
    assert wait(lambda: player.position() > 2)
    Sink.err = QtAudio.Error.UnderrunError                      # xato emas
    pump(0.3)
    assert Sink.made == 1
    Sink.err = QtAudio.Error.IOError
    assert wait(lambda: {"nodev": True} in player.states)
    assert not player.want and not player.events and Sink.made <= 1 + player.SINK_TRIES
    pump(0.7)
    assert player.states[-1] == {"nodev": True}                 # xabar ekranda qoladi
    Sink.err = QtAudio.Error.NoError
    player.play()
    assert wait(lambda: player.playing) and player.position() >= 2


def test_no_device(player, net):
    Sink.null = True
    player.load("v")
    assert wait(lambda: {"nodev": True} in player.states)
    Sink.null = False
    player.play()
    assert wait(lambda: player.playing)


def test_stuck_device_reopened_but_rebuffering_is_not_stuck(player, net, monkeypatch):
    monkeypatch.setattr(player, "SINK_STALL_S", 0.6)
    net.errors["android"] = "x"
    net.bps = 12_000                                            # ijrodan sekin: o'rtada yig'ilishini kutadi
    Sink.speed = 2.0
    player.load("v")
    t0 = time.monotonic()
    ok = wait(lambda: player.playing, 40)
    # sekin internetda ham birinchi 64-128 KB dan boshlanadi (butun qo'shiq kutilmaydi)
    assert ok and net.sent <= 3 * stream.BLOCK, (
        round(time.monotonic() - t0, 1), net.sent, len(player.src.blocks), player.dec.total, player.dec.error,
        [p.poll() for p in net.procs], player.states[-2:], net.reqs, net.calls, net.log)
    assert wait(lambda: player._need == player.REBUF, 20)
    pump(1.0)                                                   # SINK_STALL_S dan uzoq
    net.bps = 0
    assert wait(lambda: player.playing)
    pump(0.3)
    assert Sink.made == 1 and len(net.log) == 1                 # faqat android xatosi
    Sink.frozen = True
    assert wait(lambda: Sink.made == 2 or player._sink is None)
    Sink.frozen = False
    assert wait(lambda: player.playing) and "stalled" in net.log[1]


# ---------------------------------------------------------------- kukilar
def test_cookie_copy_removed_after_stream(net, tmp_path, monkeypatch):
    """Oqim kukilar nusxasi bilan ishlaydi; tugagach nusxa o'chadi (eski hisob keyingi oqimga o'tmasin), asl fayl qoladi."""
    orig = tmp_path / "cookies.txt"
    orig.write_text("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t4102444800\tSID\tx\n")
    monkeypatch.setattr(downloader, "COOKIES_BROWSER", "file")
    monkeypatch.setattr(downloader, "COOKIES_FILE", str(orig))
    for client in ("", "android"):
        src = stream.Source("https://youtu.be/x", client, "x")
        assert wait(lambda: src.ready)
        assert len(os.listdir(cookies._copies_dir())) == (0 if client else 1)
        src.close()
        assert wait(lambda: not os.listdir(cookies._copies_dir()))
    cookies.drop_copy(str(orig))
    assert "SID" in orig.read_text()


def test_clients():
    assert stream.clients_for("https://www.youtube.com/watch?v=x")[0] == "android"
    assert stream.clients_for("https://music.youtube.com/watch?v=x")[:2] == ("android", "")
    assert set(stream.clients_for("https://notyoutube.com/x")) == {""}
