"""Navbat dvigateli: ZIP, yuklash/kodlash joylari, nomlar, xatolar, buzuq fayllar, yangilanish, yt-dlp almashishi."""
import errno
import json
import os
import socket
import subprocess
import sys
import threading
import time
import types
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtGui import QGuiApplication

from app import downloader as D
from app import errors, media, paths, power, selfupdate, updater
from app.config import Settings
from app.history import History
from app.i18n import t
from app.models import ST_CANCEL, ST_DONE, ST_ERR, ST_PAUSE, ST_RUN, ST_WAIT, Track
from app.queue_store import QueueStore, is_open

_app = QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setattr(D, "_claims", {})
    monkeypatch.setattr(D, "HISTORY", None)
    monkeypatch.setattr(media, "_analyzed", {})


def _mgr(tmp_path, proc, parallel=2):
    s = Settings(str(tmp_path / "s.json"))
    s.set("download_dir", str(tmp_path / "out"))
    s.set("parallel", parallel)
    return D.DownloadManager(s, History(str(tmp_path / "h.json")), processor=proc, store=QueueStore(str(tmp_path / "q.json")))


def _wait(cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        _app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def _tracks(n, start=0):
    return [Track(video_id=f"v{i}", title=f"Song {i}", artists=["A"]) for i in range(start, start + n)]


class Proc:
    """Soxta yuklovchi: fayl yozadi va kimlar chaqirilganini eslab qoladi."""

    def __init__(self):
        self.calls = []

    def __call__(self, track, dest, **kw):
        self.calls.append(track.video_id)
        os.makedirs(dest, exist_ok=True)
        p = os.path.join(dest, track.video_id + ".mp3")
        with open(p, "wb") as f:
            f.write(b"x" * 500)
        return p, True


def _log():
    try:
        with open(os.path.join(paths.data_dir(), "error.log"), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _no_space(*a, **k):
    raise OSError(errno.ENOSPC, "Недостаточно места на диске")


# ------------------------------------------------------------------ ZIP
def test_zip_error_then_retry_only_zips(tmp_path, monkeypatch):
    proc, real = Proc(), D.make_zip
    m = _mgr(tmp_path, proc)
    monkeypatch.setattr(D, "make_zip", _no_space)
    b = m.enqueue(_tracks(3), "Z", True, False)
    assert _wait(lambda: b.finished)
    assert {(i.status, i.message) for i in b.items} == {(ST_ERR, t("err_disk"))}
    assert m.history.items == [] and is_open(b)          # arxiv yo'q: tarixga yozilmaydi, navbatda saqlanadi
    assert "download: zip of 3" in _log()
    m.shutdown(1)

    monkeypatch.setattr(D, "make_zip", real)             # dastur qayta ochildi, foydalanuvchi qayta urindi
    m2 = _mgr(tmp_path, proc)
    m2.restore()
    b = m2.batches[0]
    assert b.finished and b.counts()[ST_ERR] == 3
    m2.retry_failed(b.id)
    assert _wait(lambda: b.finished)
    assert {i.status for i in b.items} == {ST_DONE} and len(proc.calls) == 3     # qayta yuklanmadi
    assert os.listdir(tmp_path / "out") == ["Z.zip"]
    assert sorted(zipfile.ZipFile(b.zip_path).namelist()) == ["v0.mp3", "v1.mp3", "v2.mp3"]
    assert {x["path"] for x in m2.history.items} == {b.zip_path} and not is_open(b)


def test_zip_interrupted_by_exit_is_made_on_next_start(tmp_path, monkeypatch):
    proc, real = Proc(), D.make_zip
    started, go = threading.Event(), threading.Event()

    def stuck(*a, **k):
        started.set()
        go.wait(60)
        raise OSError("eski jarayon")
    monkeypatch.setattr(D, "make_zip", stuck)
    m = _mgr(tmp_path, proc)
    b = m.enqueue(_tracks(2), "Z", True, False)
    assert started.wait(30)
    assert all(i.status == ST_DONE for i in b.items) and not power.queue_idle(m.batches)   # kompyuter hali o'chmaydi
    m.shutdown(1)
    monkeypatch.setattr(D, "make_zip", real)
    m2 = _mgr(tmp_path, proc)
    m2.restore(resume=False)
    b2 = m2.batches[0]
    assert _wait(lambda: b2.finished and b2.zip_path)
    assert len(zipfile.ZipFile(b2.zip_path).namelist()) == 2 and len(proc.calls) == 2
    assert power.queue_idle(m2.batches)
    m.store._snapshot = None
    go.set()


def test_failed_append_keeps_old_archive(tmp_path):
    z, f = str(tmp_path / "a.zip"), str(tmp_path / "1.mp3")
    with open(f, "wb") as fh:
        fh.write(b"1" * 100)
    D.make_zip([f], z)
    with open(z, "rb") as fh:
        before = fh.read()
    with pytest.raises(OSError):
        D.make_zip([f, str(tmp_path / "yoq.mp3")], z, append=True)
    with open(z, "rb") as fh:
        assert fh.read() == before
    assert not os.path.exists(z + ".part")
    D.make_zip([f], z, append=True)
    assert zipfile.ZipFile(z).namelist() == ["1.mp3", "1 (2).mp3"]


def test_same_named_zips_do_not_share_archive(tmp_path, monkeypatch):
    real = D.make_zip

    def slow(*a, **k):
        time.sleep(0.3)
        return real(*a, **k)
    monkeypatch.setattr(D, "make_zip", slow)
    m = _mgr(tmp_path, Proc())
    a, b = m.enqueue(_tracks(2), "Z", True, False), m.enqueue(_tracks(2, 2), "Z", True, False)
    assert _wait(lambda: a.finished and b.finished)
    assert sorted(os.listdir(tmp_path / "out")) == ["Z (2).zip", "Z.zip"]
    assert sorted(zipfile.ZipFile(a.zip_path).namelist()) == ["v0.mp3", "v1.mp3"]
    assert sorted(zipfile.ZipFile(b.zip_path).namelist()) == ["v2.mp3", "v3.mp3"]


# ------------------------------------------------------------------ joylar (yuklash / kodlash)
class Stages(Proc):
    """Yuklash va kodlash bosqichlari alohida: test ularni ochib beradi."""

    def __init__(self):
        super().__init__()
        self.net, self.enc, self.max_net, self.max_enc = set(), set(), 0, 0
        self.net_go, self.enc_go = threading.Event(), threading.Event()
        self.lock = threading.Lock()

    def _hold(self, group, vid, go, cancel):
        with self.lock:
            group.add(vid)
            self.max_net, self.max_enc = max(self.max_net, len(self.net)), max(self.max_enc, len(self.enc))
        try:
            while not go.wait(0.01):
                if cancel.is_set():
                    raise D.Cancelled()
        finally:
            with self.lock:
                group.discard(vid)

    def __call__(self, track, dest, cancel=None, progress=None, **kw):
        self._hold(self.net, track.video_id, self.net_go, cancel)
        D.network_done(progress)
        self._hold(self.enc, track.video_id, self.enc_go, cancel)
        return super().__call__(track, dest)


def test_slots_pipeline_and_next_batch(tmp_path):
    p = Stages()
    m = _mgr(tmp_path, p, parallel=2)
    a, b = m.enqueue(_tracks(3), "A", False, False), m.enqueue(_tracks(3, 3), "B", False, False)
    assert _wait(lambda: len(p.net) == 2)
    time.sleep(0.2)
    assert p.net == {"v0", "v1"}                    # yuklash joyi 2 ta
    p.net_go.set()                                  # yuklandi: kodlash turib qolsa ham keyingi qo'shiqlar yuklanadi
    assert _wait(lambda: len(p.enc) == 2)
    assert _wait(lambda: sum(i.status == ST_RUN for i in a.items + b.items) >= 4)    # keyingi partiya ham boshlandi
    assert not p.calls
    p.enc_go.set()
    assert _wait(lambda: a.finished and b.finished)
    assert sorted(p.calls) == [f"v{i}" for i in range(6)]
    assert p.max_net <= 2 and p.max_enc <= 2
    assert all(g.active == 0 for g in m._gates)     # hamma joy qaytarilgan


def test_cancel_while_waiting_for_encode_slot(tmp_path):
    p = Stages()
    p.net_go.set()
    m = _mgr(tmp_path, p, parallel=1)
    b = m.enqueue(_tracks(4), "A", False, False)
    assert _wait(lambda: len(p.enc) == 1 and sum(i.status == ST_RUN for i in b.items) == 2)
    m.cancel(b.id)
    assert _wait(lambda: b.finished, 10)
    assert {i.status for i in b.items} == {ST_CANCEL} and not p.calls
    assert all(g.active == 0 for g in m._gates)
    p.enc_go.set()
    m.retry_failed(b.id)
    assert _wait(lambda: b.finished and b.counts()[ST_DONE] == 4)


def test_pause_resume_while_batch_is_running(tmp_path):
    p = Stages()
    m = _mgr(tmp_path, p, parallel=1)
    b = m.enqueue(_tracks(3), "A", False, False)
    assert _wait(lambda: len(p.net) == 1)
    m.pause_all()
    assert _wait(lambda: all(i.status == ST_PAUSE for i in b.items) and b.finished)
    assert not power.queue_idle(m.batches)
    m.resume_item(b.id, b.items[2].uid)
    assert _wait(lambda: p.net == {"v2"})
    m.resume_item(b.id, b.items[0].uid)             # partiya ishlab turganda davom ettirildi
    p.net_go.set()
    p.enc_go.set()
    assert _wait(lambda: b.finished and b.counts()[ST_DONE] == 2)
    assert b.items[1].status == ST_PAUSE
    m.resume_all()
    assert _wait(lambda: b.finished and b.complete)


def test_many_quick_batches_finish(tmp_path):
    p = Proc()
    m = _mgr(tmp_path, p, parallel=3)
    bs = [m.enqueue(_tracks(5, i * 5), f"B{i}", i % 3 == 0, False) for i in range(12)]
    assert _wait(lambda: all(b.finished for b in bs), 60)
    assert sorted(p.calls) == sorted(f"v{i}" for i in range(60)) and m._running == 0


# ------------------------------------------------------------------ nomlar va fayllar
def test_claim_path_same_name_different_songs(tmp_path):
    f = str(tmp_path / "A - S.mp3")
    assert D.claim_path(f, "k1") == f
    assert D.claim_path(f, "k2") == str(tmp_path / "A - S (2).mp3")
    assert D.claim_path(f, "k1") == f and D.claim_path(f, "k2").endswith("(2).mp3")


def test_same_named_songs_are_both_saved(tmp_path, monkeypatch):
    def fetch(vid, work, cancel=None, progress=None):
        src = os.path.join(work, vid + ".webm")
        with open(src, "wb") as f:
            f.write(vid.encode() * 5000)
        return src, {}

    def mp3(src, dst, *a, **k):
        with open(src, "rb") as s, open(dst, "wb") as d:
            d.write(s.read())
    monkeypatch.setattr(D, "fetch_audio", fetch)
    monkeypatch.setattr(D, "to_mp3", mp3)
    monkeypatch.setattr(D, "fetch_cover", lambda urls: None)
    monkeypatch.setattr(D, "write_tags", lambda *a, **k: None)
    m = _mgr(tmp_path, D.process_any)
    tr = [Track(video_id="aaaa", title="Muhabbat", artists=["A"]), Track(video_id="bbbb", title="Muhabbat", artists=["A"])]
    tr[1].key = "boshqa"            # nomi bir xil, qo'shiq boshqa
    b = m.enqueue(tr, "X", False, False)
    assert _wait(lambda: b.finished)
    assert {i.status for i in b.items} == {ST_DONE} and len({i.path for i in b.items}) == 2
    for i in b.items:
        with open(i.path, "rb") as f:
            assert f.read(4) == i.track.video_id.encode()


def test_same_name_after_reopening(tmp_path, monkeypatch):
    """Oldingi seansda yozilgan boshqa qo'shiq fayli bosilmaydi ham, "bor" deb o'tkazilmaydi ham."""
    f, f2 = str(tmp_path / "A - S.mp3"), str(tmp_path / "A - S (2).mp3")
    h = History(str(tmp_path / "h.json"))
    one, two = (Track(video_id=v, title="S", artists=["A"]) for v in ("v1", "v2"))
    two.key = "k2"
    for tr, p in ((one, f), (two, f2)):
        with open(p, "wb") as fh:
            fh.write(b"x")
        h.add(tr, p)
    monkeypatch.setattr(D, "HISTORY", History(h.path))
    assert D.claim_path(f, "k2", "v2") == f2 and D.claim_path(f, "k3", "v3").endswith("(3).mp3")
    assert D.claim_path(f, one.key, "v1") == f
    monkeypatch.setattr(D, "_claims", {})
    assert D.claim_path(f, "yangi versiyada boshqacha kalit", "v1") == f       # o'sha video - o'sha fayl
    monkeypatch.setattr(D, "_claims", {})
    os.remove(f)                                                              # fayli o'chirilgan nom bo'sh
    assert D.claim_path(f, "k3", "v3") == f


def test_video_redownload_after_reopening_keeps_other_video(tmp_path, monkeypatch):
    def fetch(ydl, m, cancel):
        with open(ydl.params["outtmpl"]["default"].replace("%(ext)s", "mp4"), "wb") as fh:
            fh.write(m.base.encode())

    def save(m, force=False):
        path = media.process_media(m, str(tmp_path / "out"), force=force)[0]
        h.add(m, path)
        return path
    monkeypatch.setattr(media, "_fetch", fetch)
    h = History(str(tmp_path / "h.json"))
    one, two = (media.with_opts(media.media_from_info({"id": v, "title": "Vlog", "channel": "K", "ie_key": "Youtube", "url": "u"}),
                                {"mode": "video"}) for v in ("v1", "v2"))
    p1, p2 = save(one), save(two)
    assert p1 != p2
    monkeypatch.setattr(D, "_claims", {})                 # dastur qayta ochildi
    monkeypatch.setattr(D, "HISTORY", History(h.path))
    assert save(two, force=True) == p2                    # "Qayta yuklansinmi?" -> "Ha"
    with open(p1, "rb") as f1, open(p2, "rb") as f2:
        assert (f1.read(), f2.read()) == (b"youtube:v1", b"youtube:v2")


def test_place_leaves_nothing_behind_on_error(tmp_path, monkeypatch):
    src, final = str(tmp_path / "s"), str(tmp_path / "f.mp3")
    for p, d in ((src, b"new"), (final, b"old")):
        with open(p, "wb") as f:
            f.write(d)
    with monkeypatch.context() as mp:
        def busy(a, b):
            raise PermissionError(errno.EACCES, "band")
        mp.setattr(D.os, "replace", busy)
        with pytest.raises(PermissionError):
            D.place(src, final)
    with open(final, "rb") as f:
        assert f.read() == b"old"
    assert not os.path.exists(final + ".part")


def test_fit_name_keeps_windows_path_short(monkeypatch):
    assert D.fit_name("/x", 100) == 100 or os.name == "nt"
    fake = types.SimpleNamespace(name="nt", path=types.SimpleNamespace(abspath=lambda p: p))
    monkeypatch.setattr(D, "os", fake)
    assert D.fit_name("C:\\M", 100) == 100
    long = "C:\\" + "p" * 180
    assert len(long) + 1 + D.fit_name(long, 100) + len(" (2).mp3.part") < 260
    assert D.fit_name("C:\\" + "p" * 250, 100) == 20


# ------------------------------------------------------------------ xatolar
class DownloadError(Exception):
    pass


def test_age_limit_needs_login_not_waiting():
    e = DownloadError("ERROR: [youtube] x: Sign in to confirm your age. This video may be inappropriate for some users.")
    assert errors.needs_login(e) and not errors.is_throttle(e) and not errors.is_outdated(e)
    assert errors.friendly(e) == t("err_login")
    assert errors.is_throttle(DownloadError("Sign in to confirm you’re not a bot"))


@pytest.mark.parametrize("exc, key", [
    (OSError(errno.ENOSPC, "Недостаточно места на диске"), "err_disk"),
    (RuntimeError("ffmpeg: av_interleaved_write_frame(): No space left on device"), "err_disk"),
    (OSError(errno.EACCES, "Отказано в доступе"), "err_perm"),
    (DownloadError("HTTP Error 403: Forbidden"), "err_403"),
    (RuntimeError("ffmpeg: x403y429z.webm: Invalid data found"), "err_ffmpeg"),
])
def test_friendly(exc, key):
    assert errors.friendly(exc) == t(key)


def test_random_403_in_id_is_still_network():
    assert errors.is_network(DownloadError("[youtube] aB403cd4041: The read operation timed out"))
    assert not errors.is_network(DownloadError("[youtube] abc: 403 while downloading, timed out"))


def test_download_error_is_logged_without_private_data(tmp_path):
    def proc(track, dest, **kw):
        raise RuntimeError("[youtube] v0: bad https://r1.googlevideo.com/videoplayback?ip=1.2.3.4&sig=SECRET\n"
                           "unable to open: 'C:\\Users\\Falonchi\\Music\\a.mp3' " + "z" * 500)
    m = _mgr(tmp_path, proc)
    b = m.enqueue(_tracks(1), "A", False, False)
    assert _wait(lambda: b.finished) and b.items[0].status == ST_ERR
    lines = [x for x in _log().splitlines() if "download:" in x]
    assert len(lines) == 1 and "v0 client=default yt-dlp=" in lines[0] and "RuntimeError: [youtube] v0: bad" in lines[0]
    assert not any(w in lines[0] for w in ("SECRET", "1.2.3.4", "Falonchi", "zzz")) and len(lines[0]) < 330


# ------------------------------------------------------------------ buzuq va eski fayllar
def test_corrupt_files_are_kept_and_replaced(tmp_path):
    for n in ("s.json", "h.json", "q.json"):
        (tmp_path / n).write_text('{"yarim', encoding="utf-8")
    m = _mgr(tmp_path, Proc())
    assert m.history.items == [] and m.restore() == 0
    for n in ("s.json", "h.json", "q.json"):
        assert (tmp_path / (n + ".bad")).read_text(encoding="utf-8") == '{"yarim'
    (tmp_path / "h.json").write_text("5", encoding="utf-8")
    assert History(str(tmp_path / "h.json")).items == []


def test_half_emoji_name_is_saved(tmp_path):
    h = History(str(tmp_path / "h.json"))
    h.add(Track(video_id="v", title="S \ud83d", artists=["A"]), "x.mp3")
    assert [x["video_id"] for x in History(h.path).items] == ["v"]
    s = Settings(str(tmp_path / "s.json"))
    s.set("report_name", "A \ud83d")
    assert Settings(s.path).get("report_name").startswith("A ")


def test_queue_file_from_180(tmp_path):
    """1.8.0 yozgan navbat: olib tashlangan maydonlar, tugagan ZIP elementlari, buzuq yozuvlar."""
    staging = str(tmp_path / "out" / ".musicyukla_z")
    tr = {"type": "Track", "data": {"video_id": "v1", "title": "S", "artists": ["A"]}}
    md = {"type": "Media", "data": {"video_id": "youtube:x|a320mp3", "base": "youtube:x", "title": "M", "url": "https://x",
                                    "channel_id": "UC1", "duration_s": 5, "opts": {"mode": "audio"}}}
    base = {"zip": False, "numbering": False, "force": False, "out_dir": str(tmp_path / "out"), "kbps": 320,
            "translit": False, "max_len": 100, "parallel": 2, "created": 1.0, "zip_path": "", "target_dir": "", "staging": ""}
    q = [dict(base, id="a", name="A", items=[{"uid": "u1", "status": "wait", "track": tr},
                                             {"uid": "u2", "status": "wait", "track": md}]),
         dict(base, id="z", name="Z", zip=True, staging=staging, items=[
             {"uid": "u3", "status": "done", "path": os.path.join(staging, "yoq.mp3"), "track": tr}]),
         "buzuq", {"id": "c", "items": ["buzuq"]}, {"id": "d", "items": [{"track": {"data": {}}}]}]
    (tmp_path / "q.json").write_text(json.dumps({"version": 1, "batches": q}), encoding="utf-8")
    p = Proc()

    def proc(track, dest, **kw):
        track.video_id = track.video_id.replace(":", "_").replace("|", "_")      # fayl nomi uchun
        return p(track, dest)
    m = _mgr(tmp_path, proc)
    assert m.restore() == 2 and [b.id for b in m.batches] == ["a", "z"]
    assert _wait(lambda: all(b.finished for b in m.batches))
    assert m.get("a").counts()[ST_DONE] == 2 and sorted(p.calls) == ["v1", "youtube_x_a320mp3"]
    assert not [f for f in os.listdir(tmp_path / "out") if f != "A"]      # bo'sh ZIP ham, vaqtinchalik papka ham yo'q


# ------------------------------------------------------------------ dastur yangilanishi
def _install(root, files, version):
    for rel in files:
        p = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write("x")
    man = {"version": version, "files": {r: {} for r in files if "eski" not in r and "shaxsiy" not in r}}
    with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(man, f)


def _left(root):
    return sorted(os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/") for d, _, ns in os.walk(root) for n in ns)


FILES = ["YuklaPro.exe", "shaxsiy.mp3", "_internal/a.dll", "_internal/eski/b.dll", "_internal/c.dll.old-update", "musiqa/shaxsiy.mp3"]


def test_cleanup_removes_only_leftovers_inside_internal(tmp_path):
    root = str(tmp_path / "prog")
    _install(root, FILES, paths.APP_VERSION)
    selfupdate.cleanup(root)
    assert _left(root) == ["YuklaPro.exe", "_internal/a.dll", "manifest.json", "musiqa/shaxsiy.mp3", "shaxsiy.mp3"]
    assert not os.path.exists(os.path.join(root, "_internal", "eski"))


@pytest.mark.parametrize("version, files", [("1.0.0", None), (paths.APP_VERSION, {})])
def test_cleanup_without_trusted_manifest_keeps_files(tmp_path, version, files):
    root = str(tmp_path / "prog")
    _install(root, FILES, version)
    if files is not None:
        with open(os.path.join(root, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump({"version": version, "files": files}, f)
    selfupdate.cleanup(root)
    assert {"_internal/a.dll", "_internal/eski/b.dll", "shaxsiy.mp3"} <= set(_left(root))


def test_read_failed_ignores_already_installed_version(tmp_path):
    for ver, keep in ((paths.APP_VERSION, False), ("0.9.0", False), ("99.0.0", True)):
        sdir = tmp_path / ver
        sdir.mkdir()
        os.makedirs(os.path.dirname(selfupdate.failed_marker_path()), exist_ok=True)
        with open(selfupdate.failed_marker_path(), "w", encoding="utf-8") as f:
            f.write(f"{sdir}\nband fayl")
        assert selfupdate.read_failed() == ((str(sdir), "band fayl") if keep else None)
        assert os.path.exists(selfupdate.failed_marker_path()) == keep


# ------------------------------------------------------------------ yt-dlp yangilanishi
def _ytdlp_zip(path, ver="2099.01.01", body=""):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("yt_dlp/__init__.py", body)
        z.writestr("yt_dlp/version.py", f"__version__ = '{ver}'\n")


@pytest.fixture
def no_ytdlp(monkeypatch):
    """yt_dlp import qilinmagan holat (dastur ochilishi); oxirida asl modullar qaytadi."""
    saved = {k: v for k, v in sys.modules.items() if k == "yt_dlp" or k.startswith("yt_dlp.")}
    path = list(sys.path)
    monkeypatch.setattr(sys, "path", path)

    def drop():
        sys.path[:] = [p for p in path if not p.endswith("yt-dlp.zip")]
        for k in [k for k in sys.modules if k == "yt_dlp" or k.startswith("yt_dlp.")]:
            del sys.modules[k]
    drop()
    yield drop
    drop()
    sys.modules.update(saved)


def test_ytdlp_new_file_is_used_on_next_start_and_checked_once(no_ytdlp):
    z = paths.ytdlp_update_zip()
    _ytdlp_zip(z, "2098.01.01")
    _ytdlp_zip(z + ".new")
    assert paths.setup_ytdlp_path() == "updated"
    assert updater.current_version() == "2099.01.01" and not os.path.exists(z + ".new")
    no_ytdlp()
    assert paths.setup_ytdlp_path() == "updated" and "yt_dlp" not in sys.modules     # sinov importi takrorlanmadi
    no_ytdlp()
    _ytdlp_zip(z, body="raise ImportError('buzuq')\n")       # fayl o'zgardi: belgi eskirgan, qaytadan sinaladi
    assert paths.setup_ytdlp_path() == "bundled" and z not in sys.path and os.path.exists(z + ".bad")


def test_ytdlp_update_does_not_overwrite_archive_in_use(no_ytdlp, monkeypatch):
    import requests
    z = paths.ytdlp_update_zip()
    _ytdlp_zip(z, "2098.01.01")
    _ytdlp_zip(z + ".src")
    with open(z, "rb") as f:
        before = f.read()
    with open(z + ".src", "rb") as f:
        new = f.read()

    class Resp:
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def raise_for_status(self):
            pass

        def iter_content(self, n):
            return [new]
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    monkeypatch.setattr(updater, "latest_release", lambda: ("2099.01.01", "https://x"))
    monkeypatch.setattr(sys, "path", [z, *sys.path])
    assert updater.update() == (True, "2099.01.01")
    with open(z, "rb") as f, open(z + ".new", "rb") as n:
        assert f.read() == before and n.read() == new


# ------------------------------------------------------------------ havola tahlili
class FakeYdl:
    def __init__(self, fail=None):
        self.log, self.fail = [], fail

    def process_ie_result(self, info, download=True):
        self.log.append(("cached", info["id"]))
        if self.fail:
            raise self.fail

    def extract_info(self, url, download=True):
        self.log.append(("full", url))


def test_analyzed_info_is_reused_once(monkeypatch):
    m = media.Media(video_id="youtube:x", base="youtube:x", title="T", url="https://youtu.be/x")
    info = {"id": "x", "formats": [{"format_id": "1", "url": "https://u"}], "subtitles": {}, "_private": 1}
    ev = threading.Event()

    media._remember(m.base, info)
    y = FakeYdl()
    media._fetch(y, m, ev)
    media._fetch(y, m, ev)
    assert y.log == [("cached", "x"), ("full", m.url)]          # faqat birinchi marta

    media._remember(m.base, info)                               # havola eskirgan (403): odatdagidek qayta olinadi
    y = FakeYdl(DownloadError("HTTP Error 403: Forbidden"))
    media._fetch(y, m, ev)
    assert y.log == [("cached", "x"), ("full", m.url)]

    media._remember(m.base, info)                               # vaqti o'tgan
    now = time.time()
    monkeypatch.setattr(media.time, "time", lambda: now + media.INFO_TTL + 1)
    y = FakeYdl()
    media._fetch(y, m, ev)
    assert y.log == [("full", m.url)]
    monkeypatch.undo()

    media._remember(m.base, info)                               # bekor qilingan: qayta yuklash boshlanmaydi
    ev.set()
    y = FakeYdl(D.Cancelled())
    with pytest.raises(D.Cancelled):
        media._fetch(y, m, ev)
    assert y.log == [("cached", "x")]

    for i in range(30):
        media._remember(f"b{i}", info)
    assert len(media._analyzed) == 20


# ------------------------------------------------------------------ internet bormi
def test_net_available(monkeypatch):
    import urllib.request

    import requests
    with socket.create_server(("127.0.0.1", 0)) as srv:
        port = srv.getsockname()[1]
        assert D.net_available("127.0.0.1", port, 2)
    heads = []

    def head(url, **k):
        heads.append(url)
        if "yoq" in url:
            raise requests.ConnectionError()

    def refused(*a, **k):
        raise ConnectionRefusedError()
    monkeypatch.setattr(requests, "head", head)
    monkeypatch.setattr(socket, "create_connection", refused)
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"no": "x"})
    assert not D.net_available("a.uz", 443) and heads == []
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"https": "http://127.0.0.1:1"})
    assert D.net_available("a.uz", 443) and not D.net_available("yoq.uz", 443)
    assert heads == ["https://a.uz:443/", "https://yoq.uz:443/"]


# ------------------------------------------------------------------ dastur yopilishi
@pytest.mark.parametrize("ending", [False, True])
def test_update_is_not_applied_while_windows_shuts_down(tmp_path, ending):
    code = ("import main\n"
            "from PySide6.QtWidgets import QApplication\n"
            "def run(*a):\n"
            "    win = next(w for w in QApplication.topLevelWidgets() if type(w).__name__ == 'MainWindow')\n"
            f"    win.app_ctx.app_update.staged, win.app_ctx.session_ending = 'papka', {ending}\n"
            "    return 0\n"
            "QApplication.exec = staticmethod(run)\n"
            "main.finish_update = lambda *a: print('QOLLANDI', flush=True)\n"
            "import os\n"
            "main.main()\nprint('TUGADI', flush=True)\nos._exit(0)\n")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, encoding="utf-8",
                       errors="replace", cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       env=dict(os.environ, MUSICYUKLA_NO_FIRSTRUN="1", MUSICYUKLA_RUN_KEY=r"Software\YuklaProTest\Run"))
    assert "TUGADI" in r.stdout, r.stderr[-1500:]
    assert ("QOLLANDI" in r.stdout) == (not ending)
