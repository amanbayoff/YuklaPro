"""1.6.0: "Muammo haqida xabar" (app/report.py), Top 100 va trenddagi qo'shiqlar (app/ytm.py),
fonda ishlash yordamchilari (ui/background.py) va bitta nusxa (ui/single_instance.py)."""
import os
import subprocess
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import report  # noqa: E402
from app.ytm import YTM  # noqa: E402
from fake_ytm import FakeYTMusic, song  # noqa: E402


# ---------------------------------------------------------------- hisobot
@pytest.fixture
def rep(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.setenv("COMPUTERNAME", "TEST-PC")
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "")
    monkeypatch.setattr(report, "_last_send", 0.0)
    return tmp_path


def test_sanitize_hides_personal_data(monkeypatch):
    monkeypatch.setenv("USERNAME", "Aliyev")
    text = ("C:\\Users\\Aliyev\\AppData\\Roaming\\YuklaPro\\x.txt /home/aliyev/a "
            "token=abc123 Cookie: SID=zzz; HSID=yyy ghp_" + "a" * 30 + " mail me@example.com Aliyev")
    out = report.sanitize(text)
    for bad in ("Aliyev", "aliyev", "abc123", "zzz", "yyy", "ghp_a", "me@example.com"):
        assert bad not in out, bad
    assert "C:\\Users\\***\\AppData" in out


def test_build_report_has_name_text_and_log(rep):
    os.makedirs(os.path.join(rep, "YuklaPro"), exist_ok=True)
    with open(report.log_path(), "w", encoding="utf-8") as f:
        f.write("Traceback: xato bor\n")
    path, body = report.build("", "Qo'shiq yuklanmayapti", True)
    assert path.startswith("user-errors/") and path.endswith(".txt")
    assert "TEST-PC" in path
    assert "Ism: TEST-PC" in body          # ism yozilmasa - kompyuter nomi
    assert "Qo'shiq yuklanmayapti" in body
    assert "Traceback: xato bor" in body
    assert "YuklaPro " in body
    # har safar yangi fayl nomi (bir xil ism bo'lsa ham ustiga yozilmaydi)
    assert report.build("Ali", "x", False)[0] != report.build("Ali", "x", False)[0]
    _, body2 = report.build("Ali", "x" * 9000, False)
    assert "error.log" not in body2 and body2.count("x") <= report.MAX_TEXT + 5


def test_log_tail_is_limited(rep):
    os.makedirs(os.path.join(rep, "YuklaPro"), exist_ok=True)
    with open(report.log_path(), "w", encoding="utf-8") as f:
        f.write("eski\n" * 100000 + "oxirgi qator\n")
    tail = report.read_log_tail(1000)
    assert "oxirgi qator" in tail and len(tail) <= 1010


def test_send_without_token_goes_to_outbox(rep):
    assert report.send("Ali", "muammo", False) == "queued"
    assert report.pending() == 1
    assert report.can_send_now() > 0      # 1 daqiqada bittadan ko'p emas


def test_send_uploads_and_flushes_outbox(rep, monkeypatch):
    report.send("Ali", "birinchi", False)            # token yo'q - navbatda
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "tok")
    sent = []
    monkeypatch.setattr(report, "_upload", lambda path, body, tok, timeout=20: sent.append((path, body, tok)))
    monkeypatch.setattr(report, "_last_send", 0.0)
    assert report.send("Ali", "ikkinchi", False) == "sent"
    assert report.pending() == 0
    assert len(sent) == 2 and all(p.startswith("user-errors/") and t == "tok" for p, _, t in sent)


def test_send_network_error_queues(rep, monkeypatch):
    monkeypatch.setenv("YUKLAPRO_REPORT_TOKEN", "tok")

    def boom(*a, **k):
        raise ConnectionError("no internet")
    monkeypatch.setattr(report, "_upload", boom)
    assert report.send("Ali", "x", False) == "queued"
    assert report.pending() == 1


def test_upload_request_format(monkeypatch):
    import requests
    calls = {}

    class R:
        status_code = 201
        text = "{}"

    def put(url, **kw):
        calls["url"] = url
        calls.update(kw)
        return R()
    monkeypatch.setattr(requests, "put", put)
    report._upload("user-errors/a.txt", "salom", "TOK")
    assert calls["url"] == "https://api.github.com/repos/amanbayoff/YuklaPro-reports/contents/user-errors/a.txt"
    assert calls["headers"]["Authorization"] == "Bearer TOK"
    import base64
    assert base64.b64decode(calls["json"]["content"]).decode() == "salom"
    R.status_code, R.text = 422, '{"message":"\\"sha\\" wasn\'t supplied."}'   # allaqachon bor - xato emas
    report._upload("user-errors/a.txt", "salom", "TOK")
    R.status_code, R.text = 401, "Bad credentials"
    with pytest.raises(RuntimeError):
        report._upload("user-errors/a.txt", "salom", "TOK")


def test_token_obfuscation_roundtrip(monkeypatch, tmp_path):
    monkeypatch.delenv("YUKLAPRO_REPORT_TOKEN", raising=False)
    enc = report.encode_token("github_pat_SECRET", "k3y")
    assert "SECRET" not in enc
    import types
    mod = types.ModuleType("app._report_token")
    mod.TOKEN, mod.KEY = enc, "k3y"
    monkeypatch.setitem(sys.modules, "app._report_token", mod)
    import app
    monkeypatch.setattr(app, "_report_token", mod, raising=False)
    assert report.token() == "github_pat_SECRET"


def test_make_report_token_tool(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import make_report_token as m
    out = tmp_path / "_report_token.py"
    monkeypatch.setattr(m, "OUT", str(out))
    monkeypatch.setenv("REPORTS_TOKEN", "github_pat_XYZ")
    assert m.main() == 0
    ns = {}
    exec(out.read_text(encoding="utf-8"), ns)
    assert "XYZ" not in out.read_text(encoding="utf-8")
    import base64
    data = base64.b64decode(ns["TOKEN"])
    k = ns["KEY"].encode()
    assert bytes(b ^ k[i % len(k)] for i, b in enumerate(data)).decode() == "github_pat_XYZ"
    monkeypatch.setenv("REPORTS_TOKEN", "")
    assert m.main() == 0 and not out.exists()


def test_token_file_is_gitignored():
    with open(os.path.join(ROOT, ".gitignore"), encoding="utf-8") as f:
        assert "app/_report_token.py" in f.read()


# ---------------------------------------------------------------- Top 100 va trend
@pytest.fixture
def ytm():
    FakeYTMusic.delay = 0
    FakeYTMusic.fail = None
    return YTM(factory=FakeYTMusic)


def _apple(monkeypatch, *rows):
    """Apple reytingi o'rniga: (ijrochi, nom) qatorlari yoki xato."""
    calls = []

    def chart(country):
        calls.append(country)
        if rows and isinstance(rows[0], Exception):
            raise rows[0]
        return list(rows)
    monkeypatch.setattr("app.ytm._apple_chart", chart)
    return calls


def test_trending_official_playlist(ytm, monkeypatch):
    """KZ/RU: aynan shu nomli OLAK5uy_ playlist (eski PLFgquLnL... va o'xshash nomlisi emas)."""
    calls = _apple(monkeypatch)
    for country, title in (("KZ", "Trending 20 Kazakhstan"), ("RU", "Trending 20 Russia")):
        res = ytm.trending(country)
        assert (res["method"], res["source"]) == ("trend", title)
        assert [x.title for x in res["tracks"]] == [f"Trend qo'shiq {i}" for i in range(20)]
    assert calls == []


def test_trending_uz_apple_keeps_order_and_drops_wrong_songs(ytm, monkeypatch):
    catalog = {"Peshta": [song("no", "Peshta", "Boshqa Ijrochi"), song("rmx", "Peshta (Remix)", "Xamdam Sobirov"),
                          song("ok1", "PESHTA (Official Video)", "Xamdam Sobirov")],
               "Медина": [song("ok2", "Medina", "Jah Khalib")],
               "Yo'q": [song("no2", "Yo'q edi", "Kimdir")],
               "Malohat": [],
               "I Got Love": [song("ok3", "I Got Love (feat. Рем Дигга)", "Эндшпиль")]}
    monkeypatch.setattr(FakeYTMusic, "search", lambda self, q, filter=None, limit=20: next(
        v for k, v in catalog.items() if k in q))
    calls = _apple(monkeypatch, ("Xamdam Sobirov", "Peshta"), ("Kimdir", "Yo'q"), ("Jah Khalib", "Медина"),
                   ("Xamdam Sobirov", "Malohat"), ("Miyagi & Эндшпиль", "I Got Love"))
    res = ytm.trending("UZ")
    assert [x.video_id for x in res["tracks"]] == ["ok1", "ok2", "ok3"]
    assert (res["method"], res["source"], calls) == ("apple", "Apple Music", ["UZ"])


def test_trending_apple_fills_from_rest_of_chart(ytm, monkeypatch):
    """Topilmaganlar o'rniga reytingning davomi, lekin 20 tadan ko'p emas."""
    def search(self, q, filter=None, limit=20):
        a, n = q.split(" ")
        return [] if int(a[1:]) % 2 else [song("v" + a, n, a)]
    monkeypatch.setattr(FakeYTMusic, "search", search)
    _apple(monkeypatch, *[(f"A{i}", f"Q{i}") for i in range(50)])
    assert [x.title for x in ytm.trending("UZ")["tracks"]] == [f"Q{i}" for i in range(0, 40, 2)]


def test_trending_falls_back_to_apple(ytm, monkeypatch):
    calls = _apple(monkeypatch, ("Bojalar", "Yor-yor"))
    monkeypatch.setattr(ytm, "_trending_youtube", lambda c: None)
    assert ytm.trending("KZ")["method"] == "apple"

    def boom(c):
        raise RuntimeError("net")
    monkeypatch.setattr(ytm, "_trending_youtube", boom)
    assert ytm.trending("RU")["method"] == "apple" and calls == ["KZ", "RU"]


def test_trending_cache_and_fresh(ytm, monkeypatch):
    n = []
    monkeypatch.setattr(ytm, "_trending_youtube", lambda c: n.append(c) or {"tracks": [len(n)]})
    assert ytm.trending("RU")["tracks"] == ytm.trending("RU")["tracks"] == [1]
    assert ytm.trending("RU", fresh=True)["tracks"] == [2] == ytm.trending("RU")["tracks"]


def test_trending_error_when_nothing(ytm, monkeypatch):
    from app.errors import UserError
    monkeypatch.setattr(FakeYTMusic, "search", lambda self, q, filter=None, limit=20: [])
    _apple(monkeypatch, ("A", "B"))
    with pytest.raises(UserError):
        ytm.trending("UZ")
    _apple(monkeypatch, ConnectionError("net"))
    with pytest.raises(ConnectionError):
        ytm.trending("KZ")


def test_trending_partial_network_failure(ytm, monkeypatch):
    """Qidiruvlarning ko'pi xato bersa - xato (chala ro'yxat eskisini almashtirmasin); ozi bo'lsa - keshlanmaydi."""
    bad = [15]

    def search(self, q, filter=None, limit=20):
        a, n = q.split(" ")
        if int(a[1:]) < bad[0]:
            raise ConnectionError("net")
        return [song("v" + a, n, a)]
    monkeypatch.setattr(FakeYTMusic, "search", search)
    _apple(monkeypatch, *[(f"A{i}", f"Q{i}") for i in range(20)])
    with pytest.raises(ConnectionError):
        ytm.trending("UZ")
    bad[0] = 2
    assert len(ytm.trending("UZ")["tracks"]) == 18
    bad[0] = 0
    assert len(ytm.trending("UZ")["tracks"]) == 20


def test_apple_chart_uses_backup_host(monkeypatch):
    import requests
    from app import ytm as mod
    urls = []

    class R:
        def raise_for_status(self):
            pass

        def json(self):
            return {"feed": {"results": [{"artistName": "A", "name": "B", "id": "1"}]}}

    def get(url, timeout):
        urls.append(url)
        if len(urls) == 1:
            raise requests.ConnectionError("x")
        return R()
    monkeypatch.setattr(requests, "get", get)
    assert mod._apple_chart("UZ") == [("A", "B")]
    assert len(urls) == 2 and all("/uz/music/most-played/50/songs.json" in u for u in urls)
    monkeypatch.setattr(R, "json", lambda self: {})
    with pytest.raises(KeyError):
        mod._apple_chart("UZ")


def test_top_ru_uses_top100_not_trending(ytm):
    res = ytm.charts("RU", 50)
    assert res["source"] == "Top 100 Music Videos Russia" and res["tracks"][0].title == "PESHTA"


class _Big(FakeYTMusic):
    """Chart playlisti 60 ta, ommabop playlistlar boshqa 60 tadan."""

    def get_charts(self, country="ZZ"):
        return {"countries": {"selected": {"text": "Russia"}, "options": ["RU"]},
                "videos": [{"title": "Top Russia", "playlistId": "PLbig"}], "artists": []}

    def search(self, query, filter=None, limit=20):
        return [{"browseId": f"VLPLx{query}", "title": query}]

    def get_playlist(self, pid, limit=100, **kw):
        if pid == "PLbig":
            return {"title": "Top Russia", "tracks": [song(f"b{i}", f"Chart {i}", f"A{i}") for i in range(60)]}
        h = abs(hash(pid)) % 1000
        return {"title": pid, "tracks": [song(f"x{h}_{i}", f"Boshqa {h} {i}", f"B{h}_{i}") for i in range(60)]}


def test_top100_is_filled_up_to_100():
    y = YTM(factory=_Big)
    res = y.charts("RU", 100)
    assert len(res["tracks"]) == 100
    assert res["tracks"][0].title == "Chart 0"    # avval chartning o'zi
    assert len({t.video_id for t in res["tracks"]}) == 100
    assert len(y.charts("RU", 50)["tracks"]) == 50


# ---------------------------------------------------------------- fon rejimi yordamchilari
def test_trim_memory_and_priority_do_not_fail():
    from ui import background
    assert isinstance(background.trim_memory(), bool)
    assert background.set_low_priority(True) in (True, False)
    assert background.set_low_priority(False) in (True, False)


SERVER = r"""
import sys
sys.path.insert(0, %r)
from PySide6.QtCore import QCoreApplication, QTimer
from ui.single_instance import SingleInstance
app = QCoreApplication([])
s = SingleInstance(sys.argv[1])
assert s.listen()
s.show_requested.connect(lambda: (print("SHOWN", flush=True), QTimer.singleShot(100, app.quit)))
print("READY", flush=True)
QTimer.singleShot(15000, app.quit)
app.exec()
"""


def test_single_instance_shows_running_copy():
    from PySide6.QtCore import QCoreApplication
    from ui.single_instance import notify_running, server_name
    QCoreApplication.instance() or QCoreApplication([])
    name = server_name("pytest-%d" % os.getpid())
    assert not notify_running(name, 300)          # hech kim yo'q
    p = subprocess.Popen([sys.executable, "-c", SERVER % ROOT, name], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "READY"
        assert notify_running(name)
        assert p.stdout.readline().strip() == "SHOWN"
    finally:
        p.wait(10)


def test_new_strings_have_both_languages():
    from app.i18n import STRINGS
    for k in ("report_btn", "report_title", "report_send", "report_send_log", "quit_app", "bg_running",
              "s_background", "trend_chip", "trend_songs", "err_no_trend", "method_trend", "method_apple",
              "trend_refresh", "file_missing", "file_missing_short", "redownload_q"):
        assert STRINGS[k]["uz"] and STRINGS[k]["ru"], k


def test_background_setting_default_on():
    from app.config import DEFAULTS
    assert DEFAULTS["run_in_background"] is True
    time.sleep(0)
