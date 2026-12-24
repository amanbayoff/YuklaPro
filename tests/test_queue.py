"""1-band: navbatni saqlash (queue.json), tiklash, chala fayllar va .part dan davom etish."""
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from app import downloader, media, queue_store  # noqa: E402
from app.config import Settings  # noqa: E402
from app.models import ST_CANCEL, ST_DONE, ST_PAUSE, ST_WAIT, Track  # noqa: E402
from range_server import RangeServer  # noqa: E402

_app = QGuiApplication.instance() or QGuiApplication([])


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Haqiqiy %APPDATA% / %LOCALAPPDATA% ga tegmaslik."""
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    return tmp_path


class _Hist:
    def __init__(self):
        self.added = []

    def is_downloaded(self, tr):
        return False

    def add(self, tr, path):
        self.added.append(tr.video_id)


def _settings(tmp_path):
    s = Settings(str(tmp_path / "s.json"))
    s.set("download_dir", str(tmp_path / "out"))
    s.set("parallel", 2)
    return s


def _wait(cond, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        _app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def _tracks(n):
    return [Track(video_id=f"v{i}", title=f"Song {i}", artists=["A"]) for i in range(n)]


def _ok(track, dest, **kw):
    os.makedirs(dest, exist_ok=True)
    p = os.path.join(dest, track.video_id + ".mp3")
    open(p, "wb").write(b"x")
    return p, True


# ------------------------------------------------------------------ saqlash formati
def test_atomic_write_keeps_old_file_on_crash(tmp_path, monkeypatch):
    p = str(tmp_path / "q.json")
    queue_store.atomic_write_json(p, {"a": 1})

    def boom(*a, **k):
        raise OSError("disk o'chdi")

    monkeypatch.setattr(queue_store.os, "replace", boom)
    with pytest.raises(OSError):
        queue_store.atomic_write_json(p, {"a": 2})
    assert json.load(open(p)) == {"a": 1}  # eski to'liq holat saqlandi


def test_track_and_media_roundtrip():
    tr = Track(video_id="abc", title="Bojalar - Yor (Remix)", artists=["Bojalar", "X"], album="Al",
               cover="http://c", is_video=True, source="song")
    back = queue_store.track_from_dict(json.loads(json.dumps(queue_store.track_to_dict(tr))))
    assert type(back) is Track and back.key == tr.key and back.artists == tr.artists and back.is_video
    m = media.Media(video_id="youtube:x", base="youtube:x", title="T", url="https://y/x", kind="video",
                    extractor="youtube", uploader="U", view_count=5)
    job = media.with_opts(m, {"mode": "audio", "afmt": "mp3", "kbps": 192})
    back = queue_store.track_from_dict(json.loads(json.dumps(queue_store.track_to_dict(job))))
    assert type(back) is media.Media and back.video_id == job.video_id and back.key == job.key
    assert back.opts == {"mode": "audio", "afmt": "mp3", "kbps": 192} and back.url == "https://y/x"


def test_corrupt_queue_file_is_kept_aside(tmp_path):
    p = tmp_path / "queue.json"
    p.write_text("{buzilgan", encoding="utf-8")
    st = queue_store.QueueStore(str(p))
    assert st.load() == []
    assert (tmp_path / "queue.json.bad").exists()


# ------------------------------------------------------------------ saqlash va tiklash
def test_queue_saved_and_restored_after_shutdown(tmp_path):
    gate = threading.Event()

    def slow(track, dest, *, cancel, workdir, **kw):
        os.makedirs(workdir, exist_ok=True)
        open(os.path.join(workdir, "x.webm.part"), "wb").write(b"123")  # chala fayl
        while not cancel.is_set() and not gate.is_set():
            time.sleep(0.02)
        if cancel.is_set():
            raise downloader.Cancelled()
        return _ok(track, dest)

    qp = str(tmp_path / "appdata" / "queue.json")
    os.makedirs(os.path.dirname(qp), exist_ok=True)
    m = downloader.DownloadManager(_settings(tmp_path), _Hist(), processor=slow, store=queue_store.QueueStore(qp))
    b = m.enqueue(_tracks(4), "Bojalar", False, False)
    assert _wait(lambda: sum(it.status == "run" for it in b.items) == 2)
    assert m.shutdown(timeout=5)
    data = json.load(open(qp, encoding="utf-8"))
    sts = [it["status"] for it in data["batches"][0]["items"]]
    assert sts == [ST_WAIT] * 4, sts            # ishlayotganlar ham "kutmoqda" bo'lib saqlandi
    uids = [it["uid"] for it in data["batches"][0]["items"]]
    assert os.path.isfile(os.path.join(queue_store.item_workdir(uids[0]), "x.webm.part"))  # .part qoldi

    # qayta ochish: avtomatik davom
    gate.set()
    h = _Hist()
    m2 = downloader.DownloadManager(_settings(tmp_path), h, processor=slow, store=queue_store.QueueStore(qp))
    assert m2.restore(resume=True) == 4
    b2 = m2.batches[0]
    assert b2.id == b.id and [it.uid for it in b2.items] == uids
    assert _wait(lambda: b2.finished and b2.counts()[ST_DONE] == 4)
    assert sorted(h.added) == ["v0", "v1", "v2", "v3"]
    m2.flush()
    assert json.load(open(qp, encoding="utf-8"))["batches"] == []  # tugaganlar fayldan chiqdi


def test_restore_without_autoresume_keeps_items_paused(tmp_path):
    qp = str(tmp_path / "q.json")
    m = downloader.DownloadManager(_settings(tmp_path), _Hist(), processor=_ok, store=queue_store.QueueStore(qp))
    m._closing = True  # navbatga qo'yiladi, lekin ishlamaydi
    b = downloader.Batch(id="b1", name="X", items=[downloader.Item(track=t) for t in _tracks(2)], zip=False,
                         numbering=False, force=False, out_dir=str(tmp_path / "out"), kbps=320, translit=False,
                         max_len=100, parallel=2)
    m.batches.append(b)
    m.flush()
    m2 = downloader.DownloadManager(_settings(tmp_path), _Hist(), processor=_ok, store=queue_store.QueueStore(qp))
    m2.restore(resume=False)
    assert [it.status for it in m2.batches[0].items] == [ST_PAUSE, ST_PAUSE]
    time.sleep(0.3)
    assert not m2.active()  # o'zi boshlanmadi


def test_cancel_removes_partial_files(tmp_path):
    started = threading.Event()

    def slow(track, dest, *, cancel, workdir, **kw):
        os.makedirs(workdir, exist_ok=True)
        open(os.path.join(workdir, "a.part"), "wb").write(b"1")
        started.set()
        while not cancel.is_set():
            time.sleep(0.02)
        raise downloader.Cancelled()

    m = downloader.DownloadManager(_settings(tmp_path), _Hist(), processor=slow)
    b = m.enqueue(_tracks(1), "X", False, False)
    assert started.wait(5)
    wd = queue_store.item_workdir(b.items[0].uid)
    assert os.path.isdir(wd)
    m.cancel(b.id)
    assert _wait(lambda: b.finished)
    assert b.items[0].status == ST_CANCEL and not os.path.exists(wd)


def test_cleanup_partials_older_than_7_days():
    from app.paths import partial_dir
    root = partial_dir()
    old, new = os.path.join(root, "old"), os.path.join(root, "new")
    for d in (old, new):
        os.makedirs(d)
        open(os.path.join(d, "x.part"), "wb").write(b"1")
    t8 = time.time() - 8 * 24 * 3600
    for p in (old, os.path.join(old, "x.part")):
        os.utime(p, (t8, t8))
    assert queue_store.cleanup_partials() == 1
    assert not os.path.exists(old) and os.path.exists(new)


# ------------------------------------------------------------------ .part dan davom (haqiqiy yt-dlp + ffmpeg)
@pytest.fixture
def song_server(tmp_path):
    root = tmp_path / "www"
    root.mkdir()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=330:duration=30",
                    "-c:a", "aac", "-b:a", "128k", str(root / "song.m4a")], check=True)
    srv = RangeServer(str(root), rate=120_000).start()
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    media.EXTRA_OPTS.update(proxy="")
    yield srv, os.path.getsize(root / "song.m4a")
    srv.stop()


def _song_job(url):
    m = media.Media(video_id="generic:song", base="generic:song", title="Qo'shiq", url=url, kind="audio",
                    extractor="generic", uploader="Bojalar")
    return media.with_opts(m, {"mode": "audio", "afmt": "mp3", "kbps": 128})


def test_resume_from_part_file(song_server, tmp_path):
    srv, size = song_server
    job = _song_job(srv.url("song.m4a"))
    wd = str(tmp_path / "partial" / "item1")
    cancel = threading.Event()

    def prog(x):
        if x > 0.35:
            cancel.set()

    with pytest.raises(downloader.Cancelled):
        media.process_media(job, str(tmp_path / "out"), cancel=cancel, progress=prog, workdir=wd)
    parts = [f for f in os.listdir(wd) if f.endswith(".part")]
    assert parts, os.listdir(wd)
    part_size = os.path.getsize(os.path.join(wd, parts[0]))
    assert 0 < part_size < size
    n_before = len(srv.log)

    path, _ = media.process_media(job, str(tmp_path / "out"), workdir=wd)
    assert os.path.isfile(path) and not os.path.exists(wd)  # muvaffaqiyatda chala papka o'chadi
    second = srv.log[n_before:]
    got = [(s, n) for p, s, n in second if n > 0]
    # ikkinchi seans .part hajmidan boshlab so'radi va faqat qolgan qismini oldi
    assert got and got[-1][0] >= part_size - 1024, (part_size, got)
    assert sum(n for _, n in got) <= size - part_size + 64 * 1024, (size, part_size, got)


def test_only_conversion_is_redone(song_server, tmp_path, monkeypatch):
    srv, size = song_server
    job = _song_job(srv.url("song.m4a"))
    wd = str(tmp_path / "partial" / "item2")
    real = downloader.encode_audio
    calls = []

    def flaky(src, dst, afmt, kbps, cancel=None, normalize=False):
        calls.append(src)
        if len(calls) == 1:
            open(dst, "wb").write(b"chala mp3")  # konvertatsiya o'rtada uzildi
            raise downloader.Cancelled()
        return real(src, dst, afmt, kbps, cancel, normalize)

    monkeypatch.setattr(downloader, "encode_audio", flaky)
    with pytest.raises(downloader.Cancelled):
        media.process_media(job, str(tmp_path / "out"), workdir=wd)
    served = sum(n for _, _, n in srv.log)
    assert served >= size - 1024
    path, _ = media.process_media(job, str(tmp_path / "out"), workdir=wd)
    again = sum(n for _, _, n in srv.log) - served
    # qayta yuklanmadi, faqat konvertatsiya: generic extractor fayl turini bilish uchun boshidan bitta
    # bo'lak (8 KB) o'qiydi, butun fayl (~490 KB) emas
    assert again <= 16 * 1024, again
    assert len(calls) == 2 and os.path.getsize(path) > 100_000


def test_zip_history_has_archive_path(tmp_path):
    """ZIP: tarixga tayyor arxiv yo'li yoziladi; o'chirilsa - navbat o'tkazib yubormaydi."""
    from app.history import History
    h = History(str(tmp_path / "h.json"))
    m = downloader.DownloadManager(_settings(tmp_path), h, processor=_ok)
    b = m.enqueue(_tracks(3), "X", True, False)
    assert _wait(lambda: b.finished)
    assert b.zip_path.endswith("X.zip") and {x["path"] for x in h.items} == {b.zip_path} and len(h.items) == 3
    assert {it.status for it in m.enqueue(_tracks(3), "X", True, False).items} == {"skip"}
    os.remove(b.zip_path)
    b = m.enqueue(_tracks(3), "X", False, False)
    assert _wait(lambda: b.finished) and b.counts()["done"] == 3
