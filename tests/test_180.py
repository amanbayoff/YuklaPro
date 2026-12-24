"""1.8.0: tezlik chegarasi ishlayotgan yuklashlarga, run_async o'chirilgan vidjetga, matnlar; 2.0.0: brauzer olib tashlangach
eski sozlamalar va papkalar."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402

from app import cleanup, downloader  # noqa: E402
from app.config import Settings  # noqa: E402


# ---------------------------------------------------------------- 2.0.0: ichki brauzer olib tashlandi
def test_old_browser_settings_are_ignored(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text('{"adblock": true, "sb_categories": ["x"], "browser_home": "http://a", "bookmarks": [{"title": "a"}],'
                 ' "search_engine": "yandex", "volume": 33}', encoding="utf-8")
    s = Settings(str(p))
    assert s.get("volume") == 33
    s.set("volume", 34)
    assert Settings(str(p)).get("volume") == 34 and "adblock" not in p.read_text(encoding="utf-8")


def test_drop_old_browser_only_two_folders(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "l"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "a"))
    root = tmp_path / "l" / "YuklaPro"
    for d in ("web/Default", "web-cache/Cache", "cache", "partial/x", "webx"):
        (root / d).mkdir(parents=True)
        (root / d / "f").write_text("1")
    (tmp_path / "a" / "YuklaPro").mkdir(parents=True)
    (tmp_path / "a" / "YuklaPro" / "history.json").write_text("[]")
    cleanup.drop_old_browser()
    assert sorted(os.listdir(root)) == ["cache", "partial", "webx"]
    assert (root / "partial" / "x" / "f").exists() and (tmp_path / "a" / "YuklaPro" / "history.json").exists()
    cleanup.drop_old_browser()                       # ikkinchi marta - hech narsa yo'q, xato ham yo'q


@pytest.mark.skipif(os.name == "nt", reason="symlink uchun Windows'da maxsus ruxsat kerak")
def test_drop_old_browser_does_not_follow_links(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "l"))
    other = tmp_path / "muhim"
    other.mkdir()
    (other / "f").write_text("1")
    (tmp_path / "l" / "YuklaPro").mkdir(parents=True)
    os.symlink(other, tmp_path / "l" / "YuklaPro" / "web")
    cleanup.drop_old_browser()
    assert (other / "f").exists()


# ---------------------------------------------------------------- tezlik chegarasi ishlayotgan yuklashlarga
@pytest.fixture
def _rate():
    old = downloader.RATE_LIMIT
    yield
    downloader.RATE_LIMIT = old
    downloader._live_opts.clear()


def test_rate_limit_applies_live(_rate):
    downloader.set_rate_limit(0, 1)
    a, b = {"x": 1}, {}
    with downloader.rate_tracked(a) as got, downloader.rate_tracked(b):
        assert got is a and len(downloader._live_opts) == 2
        downloader.set_rate_limit(1024, 2)
        assert a["ratelimit"] == b["ratelimit"] == 512 * 1024
        downloader.set_rate_limit(0, 2)
        assert "ratelimit" not in a and "ratelimit" not in b
        downloader.set_rate_limit(300, 1)
    assert downloader._live_opts == [] and a["ratelimit"] == 300 * 1024
    downloader.set_rate_limit(100, 1)
    assert a["ratelimit"] == 300 * 1024                                 # tugagan yuklashga endi tegilmaydi


def test_rate_tracked_removes_on_error_and_by_identity(_rate):
    a, b = {}, {}                                    # teng (==) lug'atlar: o'chirish aynan o'zini (is) olib tashlaydi
    with downloader.rate_tracked(a):
        with pytest.raises(RuntimeError):
            with downloader.rate_tracked(b):
                raise RuntimeError("x")
        assert len(downloader._live_opts) == 1 and downloader._live_opts[0] is a
    assert downloader._live_opts == []


def test_ytdlp_downloader_reads_live_params(_rate):
    """yt-dlp FileDownloader YoutubeDL.params lug'atining o'zini ishlatadi - o'zgartirish ishlayotgan yuklashga yetadi."""
    import yt_dlp
    from yt_dlp.downloader.http import HttpFD
    opts = {"quiet": True}
    with downloader.rate_tracked(opts), yt_dlp.YoutubeDL(opts) as ydl:
        fd = HttpFD(ydl, ydl.params)
        assert ydl.params is opts and fd.params is opts
        downloader.set_rate_limit(64, 1)
        assert fd.params.get("ratelimit") == 64 * 1024


# ---------------------------------------------------------------- run_async: o'chirilgan vidjet
def test_run_async_skips_deleted_owner():
    import shiboken6
    from PySide6.QtCore import QCoreApplication, QObject
    from ui import async_util
    app = QCoreApplication.instance() or QCoreApplication([])

    class Owner(QObject):
        def __init__(self):
            super().__init__()
            self.got = []

        def done(self, v):
            self.got.append(v)

    alive, dead = Owner(), Owner()
    async_util.run_async(lambda: 7, on_done=alive.done)
    async_util.run_async(lambda: 8, on_done=dead.done)
    shiboken6.delete(dead)
    end = time.time() + 10
    while async_util._active and time.time() < end:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    assert alive.got == [7] and not async_util._active


def test_safe_wrapper_swallows_only_deleted_errors():
    from ui import async_util

    def gone(_v):
        raise RuntimeError("Internal C++ object (QLabel) already deleted.")

    def other(_v):
        raise RuntimeError("boshqa xato")

    assert async_util._safe(gone)(1) is None
    with pytest.raises(RuntimeError):
        async_util._safe(other)(1)
    assert async_util._safe(lambda v: v + 1)(1) == 2


# ---------------------------------------------------------------- matnlar
def test_i18n_player_keys_and_removed_sections():
    from app.i18n import STRINGS
    for k in ("player_skip_next", "player_nodev", "player_download", "play_image", "player_net", "player_retry", "m_open_site"):
        assert STRINGS[k]["uz"] and STRINGS[k]["ru"], k
    for k in ("nav_ytmusic", "nav_youtube", "nav_browser", "web_download", "bm_add", "pip_open", "clean_web"):
        assert k not in STRINGS
