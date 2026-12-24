"""YouTube cheklovi (429 / "Sign in to confirm") va eskirgan yt-dlp xatolarini boshqarish."""
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402

from app import downloader  # noqa: E402
from app.config import Settings  # noqa: E402
from app.errors import friendly, is_outdated, is_throttle  # noqa: E402
from app.models import ST_DONE, ST_ERR, Track  # noqa: E402
from app.i18n import t  # noqa: E402

_app = QCoreApplication.instance() or QCoreApplication([])


class DownloadError(Exception):  # yt_dlp.utils.DownloadError o'rnida
    pass


E429 = "ERROR: [youtube] abc: Unable to download webpage: HTTP Error 429: Too Many Requests"
EBOT = "ERROR: [youtube] abc: Sign in to confirm you're not a bot. Use --cookies-from-browser"
E403 = "ERROR: unable to download video data: HTTP Error 403: Forbidden"
ENSIG = "ERROR: [youtube] abc: nsig extraction failed: Some formats may be missing"
EFMT = "ERROR: [youtube] abc: Requested format is not available. Use --list-formats"


def test_classification():
    for msg in (E429, EBOT):
        assert is_throttle(DownloadError(msg)), msg
    for msg in (E403, ENSIG, EFMT, EBOT):
        assert is_outdated(DownloadError(msg)), msg
    assert not is_throttle(DownloadError(E403))
    assert not is_outdated(ConnectionError("getaddrinfo failed"))
    assert not is_throttle(DownloadError("Video unavailable"))
    # 429 endi "internet yo'q" deb ko'rsatilmaydi
    from app.i18n import t
    assert friendly(DownloadError(E429)) == t("err_429")
    assert friendly(DownloadError(EBOT)) == t("err_bot")


class _Hist:
    def is_downloaded(self, tr):
        return False

    def add(self, *a):
        pass


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(downloader, "THROTTLE_WAIT", (0.2, 0.3))


def _run(tmp_path, processor, n=12, parallel=6):
    s = Settings(str(tmp_path / "s.json"))
    s.set("download_dir", str(tmp_path / "out"))
    s.set("parallel", parallel)
    m = downloader.DownloadManager(s, _Hist(), processor=processor)
    events = {"throttled": [], "outdated": [], "login": []}
    m.login_needed.connect(lambda name: events["login"].append(name))
    m.throttled.connect(lambda bid, k: events["throttled"].append(k))
    m.ytdlp_outdated.connect(lambda msg: events["outdated"].append(msg))
    tracks = [Track(video_id=f"v{i}", title=f"Song {i}", artists=["A"]) for i in range(n)]
    b = m.enqueue(tracks, "t", False, False, force=True)
    end = time.time() + 30
    while not b.finished and time.time() < end:
        _app.processEvents()
        time.sleep(0.01)
    _app.processEvents()
    assert b.finished
    return b, events


def test_throttle_lowers_parallel_waits_and_retries(tmp_path, fast):
    lock = threading.Lock()
    state = {"active": 0, "max_after": 0, "throttled_at": None, "calls": {}}

    def proc(track, dest, **kw):
        with lock:
            state["calls"][track.video_id] = state["calls"].get(track.video_id, 0) + 1
            state["active"] += 1
            if state["throttled_at"] is not None and time.monotonic() > state["throttled_at"] + 0.15:
                state["max_after"] = max(state["max_after"], state["active"])
        try:
            time.sleep(0.05)
            # v3 birinchi ikki urinishda 429, v5 bir marta "bot" xatosi
            if (track.video_id == "v3" and state["calls"]["v3"] <= 2) or \
                    (track.video_id == "v5" and state["calls"]["v5"] == 1):
                with lock:
                    if state["throttled_at"] is None:
                        state["throttled_at"] = time.monotonic()
                raise DownloadError(E429 if track.video_id == "v3" else EBOT)
            path = os.path.join(dest, track.video_id + ".mp3")
            os.makedirs(dest, exist_ok=True)
            open(path, "wb").write(b"x")
            return path, True
        finally:
            with lock:
                state["active"] -= 1

    b, ev = _run(tmp_path, proc)
    assert b.counts()[ST_DONE] == 12, [(i.track.video_id, i.status, i.message) for i in b.items]
    assert state["calls"]["v3"] == 3 and state["calls"]["v5"] == 2
    assert ev["throttled"] == [downloader.THROTTLE_PARALLEL]
    assert state["max_after"] <= downloader.THROTTLE_PARALLEL
    assert b.throttle_events == 3
    assert ev["outdated"] == []  # qayta urinishda o'tdi -> yangilash taklif qilinmaydi


def test_throttle_gives_up_after_3_retries_and_offers_update(tmp_path, fast):
    calls = {}

    def proc(track, dest, **kw):
        calls[track.video_id] = calls.get(track.video_id, 0) + 1
        if track.video_id == "v0":
            raise DownloadError(EBOT)
        if track.video_id == "v1":
            raise DownloadError(E403)
        os.makedirs(dest, exist_ok=True)
        p = os.path.join(dest, track.video_id + ".mp3")
        open(p, "wb").write(b"x")
        return p, True

    b, ev = _run(tmp_path, proc, n=4, parallel=3)
    st = {i.track.video_id: i.status for i in b.items}
    assert st == {"v0": ST_ERR, "v1": ST_ERR, "v2": ST_DONE, "v3": ST_DONE}
    assert calls["v0"] == 1 + downloader.THROTTLE_RETRIES  # 1 + 3 qayta urinish
    assert calls["v1"] == 1  # 403 cheklov emas: qayta urinilmaydi
    assert len(ev["outdated"]) == 1  # partiyada bir marta taklif
    assert ev["login"] == []  # bot tekshiruvi va 403 uchun kukilar so'ralmaydi


def test_cancel_during_throttle_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(downloader, "THROTTLE_WAIT", (30.0, 30.0))

    def proc(track, dest, **kw):
        raise DownloadError(E429)

    s = Settings(str(tmp_path / "s.json"))
    s.set("download_dir", str(tmp_path / "out"))
    m = downloader.DownloadManager(s, _Hist(), processor=proc)
    b = m.enqueue([Track(video_id="x", title="X", artists=["A"])], "t", False, False, force=True)
    time.sleep(0.5)
    t0 = time.time()
    m.cancel(b.id)
    while not b.finished and time.time() - t0 < 5:
        time.sleep(0.05)
    assert b.finished and time.time() - t0 < 3
    assert b.items[0].status == "cancel"


# ---- 16-band: kukilar faqat kerak bo'lganda so'raladi
HINT = (" Use --cookies-from-browser or --cookies for the authentication. See  "
        "https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp  for how to manually pass cookies."
        " Also see  https://github.com/yt-dlp/yt-dlp/wiki/Extractors#exporting-youtube-cookies  for tips on "
        "effectively exporting YouTube cookies")


@pytest.mark.parametrize("msg", [
    "ERROR: [youtube] abc: Sign in to confirm you're not a bot." + HINT,
    "ERROR: [youtube] abc: Requested format is not available." + HINT,
    "ERROR: unable to download video data: HTTP Error 403: Forbidden" + HINT,
    "ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader",
])
def test_cookie_hint_does_not_ask_for_cookies(msg):
    from app.errors import needs_login
    e = DownloadError(msg)
    assert not needs_login(e)
    text = friendly(e)
    assert text != t("err_login") and "cookie" not in text.lower() and "kuki" not in text.lower()


@pytest.mark.parametrize("msg", [
    "ERROR: [youtube] abc: Private video. Sign in if you've been granted access to this video." + HINT,
    "ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate for some users." + HINT,
    "ERROR: [youtube] abc: Join this channel to get access to members-only content like this video." + HINT,
])
def test_login_errors_ask_for_cookies(msg):
    from app.errors import login_site, needs_login
    e = DownloadError(msg)
    assert needs_login(e) and friendly(e) == t("err_login") and login_site(e) == ""


def test_login_error_of_other_site_does_not_offer_youtube():
    from app.errors import login_site, needs_login
    for site in ("Instagram", "Instagram:story"):
        e = DownloadError(f"ERROR: [{site}] xyz: Requested content is not available, rate-limit reached or login required" + HINT)
        assert needs_login(e) and login_site(e) == "Instagram"
        assert friendly(e) == t("err_login_site", site="Instagram") and "YouTube" not in friendly(e)


def test_messages_point_to_real_cookie_setting():
    from app.i18n import STRINGS as S
    for key in ("err_cookies_read", "err_login_site"):
        for lang in ("uz", "ru"):
            assert S["s_cookies"][lang] in S[key][lang] and S["st_tab_account"][lang] in S[key][lang], (key, lang)


def test_unknown_error_message_has_no_cookie_hint():
    text = friendly(RuntimeError("something odd happened." + HINT))
    assert "cookies" not in text.lower() and "odd happened" in text


def test_private_video_asks_for_cookies_once(tmp_path, fast):
    def proc(track, dest, **kw):
        if track.video_id in ("v1", "v2"):
            raise DownloadError("ERROR: [youtube] x: Private video. Sign in if you've been granted access." + HINT)
        os.makedirs(dest, exist_ok=True)
        p = os.path.join(dest, track.video_id + ".mp3")
        open(p, "wb").write(b"x")
        return p, True

    b, ev = _run(tmp_path, proc, n=4, parallel=1)
    assert [i.status for i in b.items] == [ST_DONE, ST_ERR, ST_ERR, ST_DONE]
    assert ev["login"] == ["Song 1"] and ev["outdated"] == []
