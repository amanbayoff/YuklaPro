"""Interfeysni offscreen rejimda to'liq sinash (soxta YouTube ma'lumotlari bilan) va skrinshotlar.

Ishga tushirish:  python tests/smoke_ui.py <skrinshot_papka>
"""
import os
import sys
import tempfile
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="my_smoke_")
os.environ.update(QT_QPA_PLATFORM=os.environ.get("QT_QPA_PLATFORM", "offscreen"),
                  APPDATA=os.path.join(TMP, "appdata"), LOCALAPPDATA=os.path.join(TMP, "local"),
                  MUSICYUKLA_RUN_KEY=r"Software\YuklaProSmoke\Run")  # haqiqiy autostart'ga tegmaslik
SHOTS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(TMP, "shots")
os.makedirs(SHOTS, exist_ok=True)

if hasattr(os, "geteuid") and os.geteuid() == 0:
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")   # root (bulut konteyneri): Chromium sandbox yo'q

from PySide6.QtCore import QCoreApplication, Qt  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)  # ichki brauzer uchun

from app.config import Settings  # noqa: E402
from app.downloader import DownloadManager  # noqa: E402
from app.history import History  # noqa: E402
from app.i18n import set_language  # noqa: E402
from app.ytm import YTM  # noqa: E402
from app.i18n import t as _t0  # noqa: E402
from fake_ytm import FakeYTMusic  # noqa: E402
from ui.images import ImageLoader  # noqa: E402
from ui.theme import ThemeManager, app_font  # noqa: E402

FAILS = []
CHECKS = []


def check(cond, name):
    CHECKS.append(name)
    if not cond:
        FAILS.append(name)
        print("FAIL:", name)
    else:
        print("ok  :", name)


app = QApplication(sys.argv)
app.setStyle("Fusion")
app.setFont(app_font())


def pump(ms=50):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.005)


def wait(cond, timeout=10, name="wait"):
    end = time.time() + timeout
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    print("TIMEOUT:", name)
    return False


def fake_pix(url):
    pm = QPixmap(240, 180 if "ytimg" in url else 240)
    h = abs(hash(url)) % 360
    pm.fill(QColor.fromHsv(h, 140, 200))
    p = QPainter(pm)
    p.setPen(QColor(255, 255, 255, 200))
    f = p.font()
    f.setPixelSize(60)
    p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "♪")
    p.end()
    return pm


ImageLoader.instance().hook = fake_pix

# soxta yuklovchi: 'ERR' bo'lgan nomlar birinchi urinishda xato beradi
attempts = {}


def fake_processor(track, dest, *, kbps, number, total, width, translit, max_len, force, cancel, progress,
                   workdir=None, normalize=False):
    from app.textutil import make_filename
    for i in range(5):
        if cancel.is_set():
            from app.downloader import Cancelled
            raise Cancelled()
        progress((i + 1) / 5)
        if hasattr(progress, "bytes"):
            progress.bytes((i + 1) * 4000, 20000)
        time.sleep(0.02)
    attempts[track.video_id] = attempts.get(track.video_id, 0) + 1
    if track.video_id in ("a3",) and attempts[track.video_id] == 1:
        raise RuntimeError("ERROR: [youtube] a3: Video unavailable")  # haqiqiy xato (tarmoq emas)
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, make_filename(track.artist_text, track.file_title, number, width=width,
                                            max_len=max_len, translit=translit))
    with open(path, "wb") as f:
        f.write(b"ID3" + b"\0" * 20000)
    return path, True


class Ctx:
    pass


ctx = Ctx()
ctx.settings = Settings()
ctx.settings.set("download_dir", os.path.join(TMP, "Music"))
ctx.settings.set("theme", "dark")
set_language("uz")
ctx.history = History()
ctx.manager = DownloadManager(ctx.settings, ctx.history, processor=fake_processor)
ctx.ytm = YTM(factory=FakeYTMusic)
ctx.theme = ThemeManager(app, ctx.settings)
ctx.ytdlp_source = "bundled"
ctx.rebuild_window = lambda: None

from ui.main_window import ARTIST, DOWNLOADS, HOME, LINKS, SETTINGS, YOUTUBE, MainWindow  # noqa: E402
import fake_media  # noqa: E402,F401  (app.media funksiyalarini soxtasiga almashtiradi)
from PySide6.QtCore import QObject, QUrl, Signal  # noqa: E402
import ui.web as _web  # noqa: E402

_web.HOME_URL = QUrl.fromLocalFile(fake_media.HOME_FILE).toString()   # internetsiz soxta "YouTube"
import app.sponsorblock as _sb  # noqa: E402
_sb_calls = []
_sb._get = lambda url, params: (_sb_calls.append(url), (404, ""))[1]   # tarmoqsiz SponsorBlock
_sb.segments.__defaults__ = (_sb._get,)


class FakeEngine(QObject):
    """Musiqa pleeri dvigateli (WebAudio) soxtasi: chaqiruvlar yoziladi, holat qo'lda yuboriladi."""
    state = Signal(dict)
    ended = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vid, self.volume, self.calls = "", 1.0, []

    def load(self, vid, url=None, start=0):
        self.vid = vid
        self.calls.append(("load", vid, start) if start else ("load", vid))

    def preload(self, vid):
        self.calls.append(("preload", vid))

    def play(self):
        self.calls.append("play")

    def pause(self):
        self.calls.append("pause")

    def seek(self, sec):
        self.calls.append(("seek", sec))

    def set_volume(self, v):
        self.volume = v

    def stop(self):
        self.vid = ""
        self.calls.append("stop")

import ui.player as _plm  # noqa: E402
_plm.MiniPlayer.engine_factory = FakeEngine
win = MainWindow(ctx)
win.resize(1366, 860)
win.show()


def shot(name):
    pump(150)
    win.grab().save(os.path.join(SHOTS, name + ".png"))


# ---------------- Bosh sahifa
wait(lambda: len(win.home.panel.model.rows) > 0, name="home load")
check(len(win.home.panel.model.rows) > 0, "Bosh sahifa: UZ top yuklandi")
check("playlist" in win.home.src.text(), "UZ: chart yo'q -> playlist fallback ishladi")
shot("01_home_dark")
kz_btn = [b for b in win.home.cgroup.buttons() if b.property("code") == "RU"][0]
kz_btn.click()
wait(lambda: "chart" in win.home.src.text() and win.home.panel.model.rows, name="ru charts")
check("YouTube Music chart" in win.home.src.text(), "RU: get_charts ishladi")
check(win.home.artists.isVisible(), "RU: top artistlar karuseli ko'rinadi")
t10 = [b for b in win.home.tgroup.buttons() if b.property("n") == 10][0]
t10.click()
wait(lambda: 0 < len(win.home.panel.model.rows) <= 10, name="top10")
check(len(win.home.panel.model.rows) == 10, "Top 10 almashtirgich")
shot("02_home_ru_top10")

# ---------------- Top 100 va trenddagi qo'shiqlar (1.6.0)
check(sorted(b.property("n") for b in win.home.tgroup.buttons()) == [0, 10, 50, 100],
      "Bosh sahifa: Top 10 / 50 / 100 va 'Trenddagi' tugmalari")
check(not win.home.btn_refresh.isVisible(), "Top rejimida trendni yangilash tugmasi yo'q")
t_trend = [b for b in win.home.tgroup.buttons() if b.property("n") == 0][0]
t_trend.click()
_m = win.home.panel.model
wait(lambda: _m.rows, name="trend")
check(len(_m.rows) == _m.rowCount() == 20 and "Trending 20 Russia" in win.home.src.text()
      and win.home.h1.text().startswith(_t0("trend_songs")), "Trenddagi qo'shiqlar: 20 ta (RU, rasmiy playlist)")
check(ctx.settings.get("home_top") == 0, "Trenddagi: tanlov saqlanadi")
shot("02b_home_trend")
# 🔄: keshni chetlab yangilaydi, xatoda eski ro'yxat qoladi (2.0.0)
import app.ytm as _ytm  # noqa: E402
_yt0, _ap0, _n = ctx.ytm._trending_youtube, _ytm._apple_chart, []


def _yt(country):
    _n.append(country)
    res = _yt0(country)
    res["tracks"].reverse()
    return res


ctx.ytm._trending_youtube = _yt
_first = _m.rows[0].video_id
check(win.home.btn_refresh.isVisible(), "Trend: yangilash tugmasi bor")
win.home.btn_refresh.click()
check(len(_m.rows) == 20 and not win.home.btn_refresh.isEnabled(), "Trend: yangilanayotganda eski ro'yxat turadi")
wait(lambda: win.home.btn_refresh.isEnabled(), name="trend refresh")
check(_n == ["RU"] and _m.rows[-1].video_id == _first, "Trend: kesh chetlab yangilandi")


def _down(country):
    raise RuntimeError("timeout")


ctx.ytm._trending_youtube = _ytm._apple_chart = _down
win.home.btn_refresh.click()
wait(lambda: win.home.btn_refresh.isEnabled(), name="trend refresh err")
check(len(_m.rows) == 20 and not win.home.status.isVisible() and win.toast_w.isVisible(),
      "Trend: yangilash xatosida ro'yxat qoladi, xabar chiqadi")
ctx.ytm._trending_youtube, _ytm._apple_chart = _yt0, _ap0

# ---------------- O'chirilgan fayllar: qayta yuklash, savol, tarix (2.0.0)
import ui.main_window as _mw  # noqa: E402
from app import media as _me  # noqa: E402
_asks, _ans, _ask0 = [], [False], _mw.ask
_mw.ask = lambda *a: (_asks.append(a[2]), _ans[0])[1]


def _dl(tracks, zip_=False):
    n = len(ctx.manager.batches)
    win.download(tracks, "T", zip_, False, False)
    if len(ctx.manager.batches) == n:
        return None
    bb = ctx.manager.batches[-1]
    wait(lambda: bb.finished, 10, "fayl partiyasi")
    pump(100)
    return bb


_tr = _m.rows[0]
_b = _dl([_tr])
_p = _b.items[0].path
check(win.file_state(_tr) == "ok" and not _asks, "Fayl: yangi qo'shiq savolsiz yuklanadi")
check(_dl([_tr]) is None and _asks == [_t0("redownload_q")], "Fayl bor: so'raydi, Yo'q - yuklanmaydi")
_ans[0] = True
_b = _dl([_tr])
check(_b.force and _b.items[0].status == "done", "Fayl bor: Ha - majburan qayta yuklanadi")
os.remove(_p)
win.check_files()
wait(lambda: win.file_state(_tr) == "missing", 5, "missing")
shot("02c_home_missing")
win.show_page(3)
win.downloads._tab(1)
pump(100)
check(win.downloads.hist.topLevelItem(0).text(2) == _t0("file_missing_short"), "Tarix: o'chirilgan fayl belgilanadi")
shot("02d_history_missing")
win.downloads._tab(0)
win.show_page(0)
_asks.clear()
_b = _dl([_tr])
check(not _asks and _b.items[0].status == "done" and os.path.exists(_p) and win.file_state(_tr) == "ok",
      "O'chirilgan fayl savolsiz qayta yuklanadi")
_b = _dl(_m.rows[:3])
check([i.status for i in _b.items] == ["skip", "done", "done"] and not _asks, "Ko'p tanlov: so'ramaydi, borini o'tkazadi")
_b = _dl(_m.rows[3:6], True)
check(all(r["path"] == _b.zip_path for r in ctx.history.recent(3)) and _b.zip_path.endswith(".zip")
      and win.file_state(_m.rows[3]) == "ok", "ZIP: tarixda tayyor arxiv yo'li")
os.remove(_b.zip_path)
_b = _dl(_m.rows[3:6])
check(all(i.status == "done" for i in _b.items), "ZIP o'chirilgan: qayta yuklanadi")
_base = _me.Media(video_id="youtube:q", title="V", base="youtube:q", url="u", extractor="youtube")
_md = _me.with_opts(_base, {"mode": "audio"})
_b = _dl([_md])
_asks.clear()
_ans[0] = False
check(win.file_state(_base) == "ok" and _dl([_md]) is None and len(_asks) == 1, "Havoladan yuklangan: fayl bor - so'raydi")
os.remove(_b.items[0].path)
win.check_files()
wait(lambda: win.file_state(_base) == "missing", 5, "media missing")
check(_dl([_md]).items[0].status == "done", "Havoladan yuklangan: o'chirilgani qayta yuklanadi")
_mw.ask = _ask0
win.downloads._clear_finished()
ctx.history.clear()
[b for b in win.home.tgroup.buttons() if b.property("n") == 100][0].click()
wait(lambda: "Top 100" in win.home.h1.text() and win.home.panel.model.rows, name="top100")
check("Top 100" in win.home.h1.text() and len(win.home.panel.model.rows) <= 100, "Top 100 tugmasi ishlaydi")
t10.click()
wait(lambda: 0 < len(win.home.panel.model.rows) <= 10, name="top10 again")
check(win.btn_report.isVisible() and win.btn_quit.isVisible(), "Yuqori panel: 'Muammo haqida xabar' va 'Chiqish'")

# ---------------- Qidiruv
win.search.setText("Божалар")
win._do_search()
wait(lambda: win.search_page.panel.model.rows, name="search")
sp = win.search_page
check(len(sp.artists.cards) == 2, "Qidiruv: artistlar topildi (kirill so'rov)")
titles = [t.title for t in sp.panel.model.rows]
check(len(titles) == len(set(t.video_id for t in sp.panel.model.rows)), "Qidiruv: videoId dublikat yo'q")
check(sum(1 for t in sp.panel.model.rows if t.clean.lower().replace("ё", "e") in ("yor-yor",)) == 1,
      "Qidiruv: Yor-yor/Official Video/Ёр-ёр bitta bo'ldi")
shot("03_search")
win.search.setText("zzz")
win._do_search()
wait(lambda: "topilmadi" in sp.status.text(), name="empty search")
check("topilmadi" in sp.status.text(), "Bo'sh qidiruv xabari")

# ---------------- Artist sahifasi
win.open_artist("UCbojalar", "Bojalar")
check(win.stack.currentIndex() == ARTIST, "Artist sahifasi ochildi")
wait(lambda: win.artist.panel.model.all, name="artist")
ap = win.artist.panel
all_titles = [t.title for t in ap.model.all]
print("   artist tracks:", all_titles)
keys = [t.key.split("|", 1)[1] for t in ap.model.all]
check(len(keys) == len(set(keys)), "Artist: kalitlar bo'yicha dublikatsiz")
check(any(t.version == "REMIX" for t in ap.model.all) and any(t.version == "LIVE" for t in ap.model.all),
      "Artist: Remix/Live belgilangan")
check(len(win.artist.albums.cards) == 8, "Artist: albom/singl karuseli (8)")
check("dublikat" in win.artist.sub.text(), "Artist: olib tashlangan dublikatlar soni ko'rsatildi")
n_all = len(ap.model.rows)
ap.btn_all.click()
pump()
check(ap.model.checked_count() == n_all, "Hammasini belgilash")
check(win.artist.actions.count.text().endswith(f"{n_all} ta"), "Belgilangan: N ta hisoblagich")
shot("04_artist_dark")
ap.btn_none.click()
pump()
check(ap.model.checked_count() == 0, "Belgini olib tashlash")
ap.cb_hide.setChecked(True)
pump()
check(all(not t.version for t in ap.model.rows) and len(ap.model.rows) < n_all, "Remix/Live yashirish filtri")
ap.cb_hide.setChecked(False)
win.artist._album_clicked(win.artist.albums.cards[0].data)
pump()
check(all(t.album_id == "MPREalb1" for t in ap.model.rows) and ap.model.rows, "Albom bo'yicha filtr")
win.artist._set_album("")
pump()
ap.model.toggle(0)
ap.model.toggle(1)
pump()
check(ap.model.checked_count() == 2, "Bitta-bitta belgilash")

# ---------------- Yuklash (ZIP)
ap.model.set_all_checked(True)
win.artist.actions.cb_zip.setChecked(True)
win.artist.actions.cb_num.setChecked(True)
win.artist.actions._sel()
b = ctx.manager.batches[-1]
check(b.zip and b.numbering, "Partiya: ZIP + raqam")
pump(100)
shot("05_artist_downloading")
wait(lambda: b.finished, 20, "batch1")
c = b.counts()
check(c["error"] == 1 and c["done"] == len(b.items) - 1, f"Bitta xato qolganlarini to'xtatmadi {c}")
check(b.zip_path.endswith("Bojalar.zip") and os.path.isfile(b.zip_path), "ZIP nomi Artist.zip")
names = zipfile.ZipFile(b.zip_path).namelist()
print("   zip:", names)
check(len(names) == c["done"], "ZIP ichida barcha tayyor fayllar")
check(all(n[:2].isdigit() and n.endswith(".mp3") for n in names), "Tartib raqami 01 - ...")
err_msg = next(it.message for it in b.items if it.status == "error")
from app.i18n import t as _tt  # noqa: E402
check(err_msg == _tt("err_unavailable"), f"Xato xabari tushunarli: {err_msg}")
win.show_page(DOWNLOADS)
shot("06_downloads_with_error")
ctx.manager.retry_failed(b.id)
wait(lambda: b.finished and b.counts()["error"] == 0, 20, "retry")
names2 = zipfile.ZipFile(b.zip_path).namelist()
check(len(names2) == len(names) + 1, "Xatolarni qayta urinish: ZIP ga qo'shildi")
check(not os.path.isdir(b.staging), "Vaqtinchalik papka tozalandi")
shot("07_downloads_done")

# ---------------- Tarix: qayta yuklanmasin
win.show_page(HOME)
win.open_artist("UCbojalar", "Bojalar")
wait(lambda: win.artist.panel.model.all, name="artist2")
check(all(ctx.history.is_downloaded(t) for t in win.artist.panel.model.rows), "Tarix: '✓ yuklangan' belgisi")
win.artist.actions.cb_zip.setChecked(False)
win.artist.actions._all()
b2 = ctx.manager.batches[-1]
check(all(it.status == "skip" for it in b2.items), "Avval yuklanganlar qayta yuklanmaydi")
wait(lambda: b2.finished, 5, "b2")
win.artist.actions.cb_force.setChecked(True)
win.artist.panel.model.set_all_checked(False)
win.artist.panel.model.toggle(0)
win.artist.actions._sel()
b3 = ctx.manager.batches[-1]
wait(lambda: b3.finished, 10, "b3")
check(b3.counts()["done"] == 1, "Majburan qayta yuklash ishladi")
check(os.path.isdir(os.path.join(TMP, "Music", "Bojalar")), "ZIPsiz: Music/Bojalar papkasiga tushdi")

# ---------------- Mavzu
win.theme.toggle()
pump(200)
check(not win.theme.is_dark(), "Kunduzgi rejimga o'tdi")
check(ctx.settings.get("theme") == "light", "Mavzu tanlovi saqlandi")
shot("08_artist_light")
win.show_page(HOME)
shot("09_home_light")
win.show_page(DOWNLOADS)
win.downloads._tab(1)
shot("10_history_light")
_old_dir = ctx.settings.get("download_dir")
_new_dir = os.path.join(TMP, "yangi papka")
check(win.downloads.btn_change_dir.isVisible(), "Yuklashlar: 'Papkani o'zgartirish' tugmasi ko'rinadi")
win.downloads.set_dir(_new_dir)
check(ctx.settings.get("download_dir") == os.path.normpath(_new_dir), "Yuklashlar: papka sozlamaga saqlandi")
check(ctx.manager.out_dir() == os.path.normpath(_new_dir), "Yuklashlar: yangi yuklashlar yangi papkaga")
check(win.downloads.dir_label.text() == os.path.normpath(_new_dir), "Yuklashlar: papka yo'li ko'rsatildi")
check(win.settings_page.ed_dir.text() == os.path.normpath(_new_dir), "Yuklashlar: sozlamalardagi papka ham yangilandi")
win.downloads.set_dir("")  # bekor qilingan tanlov hech narsani o'zgartirmaydi
check(ctx.settings.get("download_dir") == os.path.normpath(_new_dir), "Yuklashlar: bo'sh tanlov e'tiborsiz")
ctx.settings.set("download_dir", _old_dir)
win.show_page(SETTINGS)
shot("11_settings_light")
win.theme.toggle()
pump(100)
win.show_page(SETTINGS)
shot("12_settings_dark")

# ---------------- Xato holati (internet yo'q)
FakeYTMusic.fail = ConnectionError("Max retries exceeded: getaddrinfo failed")
win.search.setText("Ozoda")
win._do_search()
wait(lambda: win.search_page.btn_retry.isVisible(), 5, "net error")
check("Internet" in win.search_page.status.text(), "Internet yo'q xabari: " + win.search_page.status.text())
shot("13_search_offline")
FakeYTMusic.fail = None

# ---------------- YouTube (ichki brauzer)
win.theme.set_mode("dark")
check(win.youtube.view is None, "YouTube: brauzer dastur ochilishida yuklanmaydi (faqat bo'lim ochilganda)")
win.show_page(YOUTUBE)
yb = win.youtube
wait(lambda: yb.view is not None and yb.view.url().toString() == _web.HOME_URL, 20, "web home")
_st = []
wait(lambda: (yb.view.page().runJavaScript("(function(){var v=document.getElementById('v');"
                                          "return v?v.currentTime:-1})()", 0, _st.append), _st and _st[-1] and _st[-1] > 0.3)[1],
     20, "web video")
check(_st and isinstance(_st[-1], float) and _st[-1] > 0.3, f"YouTube: ichki brauzerda video ijro etilyapti ({_st[-1:]})")
check(not yb.btn_dl.isEnabled(), "YouTube: bosh sahifada 'Yuklab olish' o'chiq")
shot("16_youtube_browser")
win.show_page(HOME)                         # bo'limdan chiqildi -> video to'xtaydi
_p = []
wait(lambda: (yb.view.page().runJavaScript("document.getElementById('v').paused", 0, _p.append), _p and _p[-1] is True)[1],
     10, "web pause")
check(_p and _p[-1] is True, "YouTube: boshqa bo'limga o'tilsa video fonda o'ynab qolmaydi")
win.show_page(YOUTUBE)
win.search.setText("Bojalar yangi")
win._do_search()
check(yb.url().startswith("https://www.youtube.com/results?search_query=Bojalar+yangi"),
      "YouTube: yuqoridagi qidiruv YouTube'da qidiradi: " + yb.url())
yb.open("https://www.youtube.com/watch?v=abcdefghij1&t=30s")
wait(lambda: yb.btn_dl.isEnabled(), 10, "dl enabled")
check(yb.btn_dl.isEnabled() and yb.address.text().startswith("https://www.youtube.com/watch?v=abcdefghij1"),
      "YouTube: video sahifasida 'Yuklab olish' yoqiladi")
_n = len(ctx.manager.batches)
_acts = [a_ for a_ in yb.dl_menu.actions() if not a_.isSeparator()]
check(len(_acts) == 8, f"YouTube: 'Yuklab olish' menyusida 7 format + 'Boshqa formatlar' ({len(_acts)})")
_acts[2].trigger()                          # 720p MP4
wait(lambda: len(ctx.manager.batches) > _n, 10, "web dl")
bv = ctx.manager.batches[-1]
check(len(bv.items) == 1 and getattr(bv.items[0].track, "opts", {}).get("height") == 720
      and bv.items[0].track.video_id.endswith("abcdefghij1|v720mp4"), "YouTube: brauzerdagi video 720p MP4 navbatga qo'shildi")
wait(lambda: bv.finished, 15, "yt batch")
check(bv.counts()["done"] == 1, "YouTube: video yuklandi")
_acts[-1].trigger()                         # Boshqa formatlar -> havola sahifasi
check(win.stack.currentIndex() == LINKS and "abcdefghij1" in win.links.input.toPlainText(),
      "YouTube: 'Boshqa formatlar va pleylist' havola sahifasida ochildi")
wait(lambda: win.links.btn_analyze.isEnabled(), 10, "links from web")
win.open_video(fake_media.media_from_info({"id": "abcdefghij2", "title": "V2", "ie_key": "Youtube",
                                           "url": "https://www.youtube.com/watch?v=abcdefghij2"}))
check(win.stack.currentIndex() == YOUTUBE and "abcdefghij2" in yb.url(), "Havoladagi videoni ochish -> ichki brauzer")
yb.open(_web.HOME_URL)

# ---------------- Havoladan yuklash
win.show_page(LINKS)
lp = win.links
lp.input.setPlainText("https://www.youtube.com/playlist?list=PLtest\nhttps://www.pinterest.com/pin/123/\nhttps://bad.example/x")
lp.analyze()
wait(lambda: lp.btn_analyze.isEnabled(), 10, "links")
check(len(lp.panel.model.rows) == 6, f"Havola: playlist(5) + rasm(1) topildi ({len(lp.panel.model.rows)})")
check("Ochilmadi" in lp.status.text(), "Havola: xato havola uchun tushunarli xabar")
check(any(m.kind == "image" for m in lp.panel.model.rows), "Havola: Pinterest rasm deb aniqlandi")
lp.actions.picker._set(lp.actions.picker.mode, "audio")
check(not lp.actions.picker.height_.isVisible() and lp.actions.picker.afmt.isVisible(),
      "Format tanlash: audio rejimida bitreyt/format ko'rinadi")
shot("20_links_dark")
lp.actions.cb_zip.setChecked(True)
lp.actions._sel()
bl = ctx.manager.batches[-1]
check(bl.name == "Test playlist" or bl.name.startswith("Havolalar"), "Havola: partiya nomi " + bl.name)
wait(lambda: bl.finished, 15, "links batch")
check(bl.counts()["done"] == 6 and bl.zip_path.endswith(".zip"), "Havola: hammasi yuklandi va ZIP qilindi")
win.theme.toggle()
pump(100)
shot("21_links_light")
win.show_page(YOUTUBE)
pump(500)
shot("22_youtube_light")
win.theme.toggle()
win.show_page(HOME)

# ---------------- Rus tili
set_language("ru")
win2 = MainWindow(ctx)
win2.resize(1366, 860)
win2.show()
win.close()
win = win2
wait(lambda: win.home.panel.model.rows, name="ru home")
check(win.nav_btns[HOME].text().strip() == "Главная", "Rus tili")
shot("14_home_ru")
set_language("uz")

# kichik oyna
win.resize(1000, 640)
win.open_artist("UCbojalar", "Bojalar")
wait(lambda: win.artist.panel.model.all, name="artist small")
shot("15_artist_small_window")

# ---------------- yt-dlp: eskirgan xato -> taklif, yangilangach -> qayta ishga tushirish
win.resize(1366, 860)
win.show_page(HOME)
ctx.ytdlp_pending, ctx.ytdlp_offered = "", False
restarted = []
ctx.restart = lambda: restarted.append(1)
ctx.manager.ytdlp_outdated.emit("YouTube xatosi (403)")
pump(100)
check(win.update_bar.isVisible() and win.update_bar.mode == "offer"
      and win.update_bar.btn_update.isVisible(), "yt-dlp: xatodan keyin yangilash taklifi")
shot("24_update_offer")
ctx.manager.ytdlp_outdated.emit("yana")
check(win.update_bar.text.text().find("403") >= 0, "yt-dlp: taklif sessiyada bir marta")
win.ytdlp_updated("2099.01.01")
pump(100)
check(win.update_bar.mode == "restart" and win.update_bar.btn_restart.isVisible()
      and not win.update_bar.btn_update.isVisible(), "yt-dlp: yangilangach 'Qayta ishga tushirish'")
shot("25_update_restart")
win.settings_page.update_ytdlp(silent=True)  # kutilayotgan yangilanish bor -> qayta yuklamaydi
check(not win.settings_page.btn_restart.isHidden(), "yt-dlp: sozlamalarda ham qayta ishga tushirish tugmasi")
win.update_bar.btn_restart.click()
pump(50)
check(restarted == [1], "yt-dlp: tugma ilovani qayta ishga tushiradi")
# yuklash ketayotganda ham tasdiq oynasisiz (modal oyna bo'lsa test shu yerda osilib qolardi)
_orig_active = ctx.manager.active
ctx.manager.active = lambda: True
win.update_bar.btn_restart.click()
pump(50)
ctx.manager.active = _orig_active
check(restarted == [1, 1], "yt-dlp: yuklashlar ketayotganda ham tasdiqsiz qayta ishga tushadi")
win._force_close = False
# oyna qayta qurilsa (til o'zgarsa) ham panel saqlanadi
win3 = MainWindow(ctx)
win3.resize(1366, 860)
win3.show()
pump(100)
check(win3.update_bar.mode == "restart" and win3.update_bar.isVisible(), "yt-dlp: qayta qurilgan oynada ham ko'rinadi")
win.close()
win = win3
ctx.ytdlp_pending = ""

# ---------------- Yuklashlar: ⏸/▶
from app.downloader import Batch, Item  # noqa: E402
from app.models import ST_DONE as _DONE, ST_PAUSE as _PAUSE, Track as _Track  # noqa: E402

pb = Batch(id="pausedb", name="To'xtatilgan partiya",
           items=[Item(track=_Track(video_id=f"p{i}", title=f"Pauza {i}", artists=["Bojalar"]), status=_PAUSE)
                  for i in range(3)],
           zip=False, numbering=False, force=False, out_dir=os.path.join(TMP, "Music"), kbps=320,
           translit=False, max_len=100, parallel=2, finished=True)
ctx.manager._add_batch(pb)
win.show_page(DOWNLOADS)
win.downloads._tab(0)
pump(150)
card = win.downloads.cards.get("pausedb")
from app.i18n import t as _t  # noqa: E402
check(card is not None and card.state.text() == _t("batch_paused", n=3), "Yuklashlar: to'xtatilgan partiya kartasi")
tb = card.toggles["p0"]
check(tb.isVisible() and tb.property("icon_name") == "play", "Yuklashlar: to'xtatilgan elementda ▶ tugmasi")
check(win.downloads.btn_pause_all.isVisible() and win.downloads.btn_resume_all.isVisible(),
      "Yuklashlar: 'Hammasini to'xtatish' va 'Hammasini davom ettirish'")
shot("26_downloads_paused")
tb.click()
wait(lambda: pb.items[0].status == _DONE, name="resume one")
pump(100)
check(pb.items[0].status == _DONE and pb.items[1].status == _PAUSE, "Yuklashlar: ▶ faqat shu elementni davom ettirdi")
check("p0" not in card.toggles and card.tree.itemWidget(card.items["p0"], 3) is None, "Yuklashlar: tugagan elementda tugma yashirildi")
win.downloads.btn_resume_all.click()
wait(lambda: pb.complete, name="resume all")
check(pb.complete and all(it.status == _DONE for it in pb.items), "Yuklashlar: hammasini davom ettirish")
from app.models import ST_NET as _NET  # noqa: E402
nb = Batch(id="netb", name="Internet", items=[Item(track=_Track(video_id="n0", title="Tarmoq", artists=["Bojalar"]),
                                                   status=_NET)],
           zip=False, numbering=False, force=False, out_dir=os.path.join(TMP, "Music"), kbps=320,
           translit=False, max_len=100, parallel=1)
ctx.manager._add_batch(nb)
pump(100)
ncard = win.downloads.cards["netb"]
check(ncard.items["n0"].text(2) == _t("st_net") and ncard.toggles["n0"].property("icon_name") == "pause",
      "Yuklashlar: 'Internet kutilmoqda' holati va ⏸ tugmasi")
win.theme.toggle()
pump(100)
shot("27_downloads_light")
win.theme.toggle()
nb.items[0].status = _DONE
nb.finished = True

# ---------------- Bildirishnoma: partiya tugaganda (oyna orqada -> Windows, oldinda -> ichki xabar)
from ui.notifier import Notifier  # noqa: E402


class FakeNotifier(Notifier):
    @staticmethod
    def available():
        return True

    def notify(self, title, text):
        self.sent.append((title, text))
        return True


ctx.notifier = FakeNotifier()
ctx.window = win
win._is_foreground = lambda: False
tracks3 = [_Track(video_id=f"nt{i}", title=f"Bildirish {i}", artists=["Bojalar"]) for i in range(3)]
nb1 = ctx.manager.enqueue(tracks3, "Bojalar", False, False, force=True)
wait(lambda: nb1.finished and nb1.complete, 10, "notify batch")
pump(200)
check(ctx.notifier.sent == [("YuklaPro", _t("notify_body", name="Bojalar", done=3))],
      f"Bildirishnoma: oyna orqada -> Windows bildirishnomasi {ctx.notifier.sent}")
win.show_page(HOME)
ctx.notifier.clicked.emit()
pump(100)
check(win.stack.currentWidget() is win.downloads, "Bildirishnoma: bosilganda 'Yuklashlar' ochildi")
win._is_foreground = lambda: True
win.toast_w.hide()
nb2 = ctx.manager.enqueue([_Track(video_id="nt9", title="Oldinda", artists=["Bojalar"])], "Oldinda", False, False,
                          force=True)
wait(lambda: nb2.finished and nb2.complete, 10, "notify batch 2")
pump(200)
check(len(ctx.notifier.sent) == 1 and win.toast_w.isVisible() and "Oldinda" in win.toast_w.text(),
      "Bildirishnoma: oyna oldinda -> faqat ichki xabar")
ctx.settings.set("notify", False)
win._is_foreground = lambda: False
nb3 = ctx.manager.enqueue([_Track(video_id="nt8", title="O'chiq", artists=["Bojalar"])], "Ochiq", False, False,
                          force=True)
wait(lambda: nb3.finished and nb3.complete, 10, "notify batch 3")
pump(200)
check(len(ctx.notifier.sent) == 1, "Bildirishnoma: sozlamada o'chirilsa chiqmaydi")
ctx.settings.set("notify", True)
del win._is_foreground

# ---------------- Sozlamalar: yuklashlar xatti-harakati
cbs = win.settings_page.cbs
check(cbs.get("auto_resume") is not None and cbs["auto_resume"].isChecked(),
      "Sozlama: ochilganda tugallanmaganlarni davom ettirish (standart yoqilgan)")
cbs["auto_resume"].setChecked(False)
check(ctx.settings.get("auto_resume") is False, "Sozlama: davom ettirish o'chirildi va saqlandi")
cbs["auto_resume"].setChecked(True)
check(cbs.get("normalize") is not None and cbs["normalize"].isChecked(), "Sozlama: ovozni tenglash (standart yoqilgan)")
cbs["normalize"].setChecked(False)
b_off = ctx.manager.enqueue([_Track(video_id="norm0", title="N", artists=["A"])], "N", False, False, force=True)
check(b_off is not None and b_off.normalize is False, "Sozlama: tenglash o'chiq -> yangi partiyaga o'tdi")
cbs["normalize"].setChecked(True)
# ---------------- Kukilar: cookies.txt fayli
from PySide6.QtWidgets import QFileDialog  # noqa: E402
from app import downloader as _dl  # noqa: E402

sp = win.settings_page
ck = os.path.join(TMP, "cookies.txt")
with open(ck, "w", encoding="utf-8") as _f:
    _f.write("# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t4102444800\tSAPISID\tx\n"
             ".youtube.com\tTRUE\t/\tTRUE\t4102444800\tPREF\ty\n")
_orig_dlg = QFileDialog.getOpenFileName
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: ("", ""))   # foydalanuvchi bekor qildi
sp.cmb_cookies.setCurrentIndex(sp.cmb_cookies.findData("file"))
check(sp.cmb_cookies.itemData(sp.cmb_cookies.currentIndex()) == "" and ctx.settings.get("cookies_browser") == "",
      "Kukilar: fayl tanlanmasa oldingi tanlov qoladi")
QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (ck, ""))
sp.cmb_cookies.setCurrentIndex(sp.cmb_cookies.findData("file"))
wait(lambda: "✓" in sp.lbl_cookies.text(), 5, "cookie check")
check(ctx.settings.get("cookies_browser") == "file" and ctx.settings.get("cookies_file") == ck
      and _dl.COOKIES_BROWSER == "file" and _dl.COOKIES_FILE == ck, "Kukilar: cookies.txt tanlandi va saqlandi")
check(sp.lbl_cookies.text() == _t("cookies_ok", n=2), f"Kukilar: tekshiruv natijasi ko'rindi: {sp.lbl_cookies.text()}")
check(not sp.btn_cookie_file.isHidden() and not sp.btn_cookie_check.isHidden(), "Kukilar: 'Faylni tanlash' va 'Tekshirish'")
win.show_page(SETTINGS)
shot("28_settings_cookies")
sp.cmb_cookies.setCurrentIndex(sp.cmb_cookies.findData("brave"))
check(sp.lbl_cookies.text() == _t("cookies_chromium_warn") and sp.btn_cookie_file.isHidden(),
      "Kukilar: Brave tanlanganda shifrlash ogohlantirishi")
sp.cmb_cookies.setCurrentIndex(sp.cmb_cookies.findData(""))
check(_dl.COOKIES_BROWSER == "" and sp.btn_cookie_check.isHidden(), "Kukilar: 'Ishlatilmasin' ga qaytdi")
QFileDialog.getOpenFileName = _orig_dlg

# ---------------- 1.2.0: tezlik chegarasi, fayl bor bo'lsa, hammasi yuklangach
sp.cmb_rate.setCurrentIndex(sp.cmb_rate.findData(2048))
check(ctx.settings.get("rate_limit_kbs") == 2048
      and _dl.RATE_LIMIT == 2048 * 1024 // int(ctx.settings.get("parallel")), "Tezlik: 2 MB/s parallel bo'yicha bo'lindi")
sp.sp_par.setValue(2)
check(_dl.RATE_LIMIT == 2048 * 1024 // 2, "Tezlik: parallel soni o'zgarsa qayta hisoblandi")
sp.cmb_rate.setCurrentIndex(0)
check(_dl.RATE_LIMIT == 0 and "ratelimit" not in _dl.ytdlp_base_opts(), "Tezlik: cheklovsiz")
sp.cmb_exists.setCurrentIndex(sp.cmb_exists.findData("rename"))
check(ctx.settings.get("on_exists") == "rename" and _dl.ON_EXISTS == "rename", "Fayl bor bo'lsa: 'Yangi nom' saqlandi")
sp.cmb_exists.setCurrentIndex(sp.cmb_exists.findData("auto"))
check(_dl.ON_EXISTS == "auto", "Fayl bor bo'lsa: standartga qaytdi")
win.show_page(SETTINGS)
shot("29_settings_new")

_power_calls = []
win.power_runner = lambda a: _power_calls.append(a) or True
win.power_delay = 2
ctx.manager.cancel(None)  # oldingi sinovlardan qolgan to'xtatilganlar navbatni "band" qilmasin
wait(lambda: not ctx.manager.active(), 10, "cancel all")
pump(300)
sp.cmb_after.setCurrentIndex(sp.cmb_after.findData("sleep"))
check(ctx.settings.get("after_all") == "sleep", "Hammasi yuklangach: 'Uxlatish' tanlandi")
ctx.manager.enqueue([_Track(video_id="pw1", title="Oxirgi", artists=["A"])], "Oxirgi", False, False, force=True)
wait(lambda: getattr(win, "_power_box", None) is not None, 15, "power box")
check(win._power_box is not None and win._power_box.isVisible(), "Hammasi yuklangach: ogohlantirish oynasi chiqdi")
check(ctx.settings.get("after_all") == "none" and sp.cmb_after.itemData(sp.cmb_after.currentIndex()) == "none",
      "Hammasi yuklangach: tanlov bir martalik ('Hech narsa'ga qaytdi)")
shot("30_power_countdown")
wait(lambda: _power_calls, 6, "power fire")
check(_power_calls == ["sleep"], "Hammasi yuklangach: vaqt tugagach uxlatish chaqirildi")
# bekor qilish
_power_calls.clear()
ctx.settings.set("after_all", "shutdown")
win._maybe_power_action()
_cancel_btn = [b for b in win._power_box.buttons() if b is not win._power_now][0]
_cancel_btn.click()
pump(3000)
check(not _power_calls and win._power_box is None, "Hammasi yuklangach: 'Bekor qilish' o'chirishni to'xtatdi")
# to'xtatilgan element bo'lsa ishlamaydi
_pb = ctx.manager.enqueue([_Track(video_id="pw2", title="P", artists=["A"])], "P", False, False, force=True)
ctx.manager.pause_all()
pump(500)
ctx.settings.set("after_all", "shutdown")
win._maybe_power_action()
check(getattr(win, "_power_box", None) is None and any(it.status == "pause" for it in _pb.items),
      "Hammasi yuklangach: ⏸ bor bo'lsa o'chirmaydi")
ctx.settings.set("after_all", "none")
ctx.manager.cancel(None)
win.power_runner = None

if os.name == "nt":
    from app import autostart  # noqa: E402
    check("autostart" in cbs and not cbs["autostart"].isChecked(), "Sozlama: Windows bilan ishga tushish (standart o'chiq)")
    cbs["autostart"].setChecked(True)
    check(ctx.settings.get("autostart") is True and (autostart.current() or "").endswith("--minimized"),
          "Sozlama: autostart yoqildi (Run yozuvi --minimized bilan)")
    cbs["autostart"].setChecked(False)
    check(not autostart.is_enabled() and ctx.settings.get("autostart") is False, "Sozlama: autostart o'chirildi")
    import winreg  # noqa: E402
    for _k in (r"Software\YuklaProSmoke\Run", r"Software\YuklaProSmoke"):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, _k)
        except OSError:
            pass

# ---------------- Kukilar faqat kerak bo'lganda (16-band): "akkaunt kerak" xatosidan keyin taklif


ctx.settings.set("cookies_browser", "")
ctx.login_offered = False
win.update_bar.hide()
check(not win.update_bar.isVisible(), "Kukilar: oddiy holatda hech narsa so'ralmaydi")
ctx.manager.login_needed.emit("Yopiq qo'shiq")
pump(50)
check(win.update_bar.isVisible() and win.update_bar.mode == "login" and win.update_bar.btn_cookies.isVisible()
      and "Yopiq qo'shiq" in win.update_bar.text.text(), "Kukilar: yopiq video -> 'Kukilarni ulash' taklifi")
shot("42_login_offer")
win.update_bar.btn_cookies.click()
pump(100)
check(win.stack.currentWidget() is win.settings_page and not win.update_bar.isVisible(),
      "Kukilar: tugma sozlamalarga olib boradi")
win.settings_page.cmb_cookies.hidePopup()
ctx.manager.login_needed.emit("yana")
pump(50)
check(not win.update_bar.isVisible(), "Kukilar: taklif sessiyada bir marta")
ctx.login_offered = False
ctx.settings.set("cookies_browser", "firefox")
ctx.manager.login_needed.emit("yana")
pump(50)
check(not win.update_bar.isVisible(), "Kukilar: allaqachon ulangan bo'lsa taklif yo'q")
ctx.settings.set("cookies_browser", "")


# ---------------- Dastur yangilanishi (15-band): tekshirish -> panel -> yuklash -> qayta ishga tushirish
from ui.app_update import AVAILABLE, READY, AppUpdate  # noqa: E402
from app.i18n import t  # noqa: E402

check(win.settings_page.lbl_app.text() == t("app_dev") and not win.settings_page.btn_app.isEnabled(),
      "Yangilanish: .py da ishga tushganda o'chiq")
_upd_info = {"version": "99.0.0", "files": {}, "patches": {},
             "setup": {"name": "YuklaPro-Setup-99.0.0.exe", "size": 5_200_000, "sha256": "0" * 64}}
_staged = []


def _fake_stage(plan, root, progress=None):
    progress(50)
    _staged.append(plan.mode)
    return TMP


ctx.app_update = AppUpdate(ctx.settings, supported=True, fetch=lambda: _upd_info, stage=_fake_stage,
                           plan_args=lambda: (None, False))
win._force_close = True
win.close()
win = MainWindow(ctx)
ctx.window = win
win.resize(1366, 860)
win.show()
pump(100)
_sp = win.settings_page
check(_sp.btn_app.isEnabled() and _sp.btn_app.text() == t("app_check"), "Yangilanish: 'Tekshirish' tugmasi")
_sp.btn_app.click()
wait(lambda: ctx.app_update.state == AVAILABLE, name="app update check")
pump(50)
check(win.update_bar.isVisible() and win.update_bar.mode == "app" and win.update_bar.btn_update.isVisible()
      and "99.0.0" in win.update_bar.text.text() and "5.2" in win.update_bar.text.text(),
      "Yangilanish: panelda yangi versiya va hajmi")
check(_sp.btn_app.text() == t("upd_btn"), "Yangilanish: sozlamalarda 'Yangilash'")
shot("40_app_update_offer")
win.update_bar.btn_update.click()
wait(lambda: ctx.app_update.state == READY, name="app update stage")
pump(50)
check(_staged == ["full"] and win.update_bar.btn_restart.isVisible() and not win.update_bar.btn_update.isVisible(),
      "Yangilanish: yuklangach 'Qayta ishga tushirish'")
check(_sp.btn_app.text() == t("restart_btn"), "Yangilanish: sozlamalarda ham 'Qayta ishga tushirish'")
shot("41_app_update_ready")
restarted.clear()
_sp.btn_app.click()
pump(50)
check(restarted == [1], "Yangilanish: tugma qayta ishga tushiradi")

# ---------------- "YouTube'ga kirish" (17-band): o'z brauzeri, kukilar avtomatik ulanadi
import threading as _th  # noqa: E402
from app import browser_login as _bl  # noqa: E402
from ui.yt_login import YtLogin  # noqa: E402

_login_go = _th.Event()
_login_calls = []


def _fake_login(browser, progress=None, cancel=None):
    _login_calls.append(browser["id"])
    progress("wait")
    while not _login_go.wait(0.02):
        if cancel.is_set():
            raise _bl.LoginError("cancelled")
    path = _bl.cookies_path()
    _bl.write_netscape([{"name": "LOGIN_INFO", "value": "x", "domain": ".youtube.com", "path": "/",
                         "expires": 2000000000, "secure": True, "httpOnly": True}], path)
    return {"browser": browser["id"], "name": browser["name"], "count": 1, "path": path}


ctx.settings.set("cookies_browser", "")
ctx.settings.set("cookies_file", "")
ctx.yt_login = YtLogin(ctx.settings, browsers=[
    {"id": "edge", "name": "Microsoft Edge", "kind": "chromium", "exe": "msedge.exe"},
    {"id": "firefox", "name": "Firefox", "kind": "firefox", "exe": "firefox.exe"}], login=_fake_login)
ctx.login_offered = False
win._force_close = True
win.close()
win = MainWindow(ctx)
ctx.window = win
win.resize(1366, 860)
win.show()
pump(100)
_sp = win.settings_page
check(_sp.cmb_browser.count() == 2 and _sp.cmb_browser.currentData() == "edge" and _sp.btn_yt.text() == t("login_btn")
      and _sp.btn_yt_logout.isHidden() and _sp.lbl_yt.text() == t("yt_not_connected"),
      "YouTube hisobi: brauzerlar ro'yxati, 'YouTube'ga kirish' tugmasi")
ctx.manager.login_needed.emit("Yopiq video")
pump(50)
check(win.update_bar.mode == "login" and win.update_bar.btn_cookies.text() == t("login_btn"),
      "YouTube hisobi: yopiq video -> 'YouTube'ga kirish' taklifi")
win.update_bar.btn_cookies.click()
wait(lambda: ctx.yt_login.phase == "wait", name="login wait")
pump(50)
check(win.stack.currentWidget() is _sp and _login_calls == ["edge"] and _sp.btn_yt.text() == t("yt_cancel")
      and "Microsoft Edge" in _sp.lbl_yt.text(), "YouTube hisobi: taklif tugmasi brauzerni ochadi, kirish kutiladi")
shot("43_yt_login_wait")
_sp.btn_yt.click()  # bekor qilish
wait(lambda: ctx.yt_login.state == "idle", name="login cancel")
check(ctx.settings.get("cookies_browser") == "", "YouTube hisobi: bekor qilinsa hech narsa o'zgarmaydi")
_sp.cmb_browser.setCurrentIndex(1)
_sp.btn_yt.click()
wait(lambda: ctx.yt_login.phase == "wait", name="login wait 2")
_login_go.set()
wait(lambda: ctx.yt_login.state == "idle" and ctx.yt_login.info() is not None, name="login done")
pump(50)
from app import downloader as _dl  # noqa: E402
check(ctx.settings.get("cookies_browser") == "file" and ctx.settings.get("cookies_file") == _bl.cookies_path()
      and _dl.COOKIES_FILE == _bl.cookies_path() and _sp.cmb_cookies.currentData() == "file",
      "YouTube hisobi: kirgach kukilar avtomatik ulandi")
check(_sp.lbl_yt.text().startswith("✓") and "Firefox" in _sp.lbl_yt.text() and not _sp.btn_yt_logout.isHidden(),
      "YouTube hisobi: 'Ulangan' holati va 'Chiqish' tugmasi")
check(_sp.btn_yt.isHidden() and _sp.cmb_browser.isHidden(),
      "YouTube hisobi: kirilgan - 'YouTube'ga kirish' tugmasi yashirin, faqat 'Chiqish'")
shot("44_yt_login_ok")
ctx.login_offered = False
ctx.manager.login_needed.emit("Boshqa yopiq video")
pump(50)
check(win.update_bar.isVisible() and win.update_bar.mode == "login", "YouTube hisobi: kukilar eskirsa qayta taklif")
win.update_bar.hide()
_sp.btn_yt_logout.click()
pump(50)
check(ctx.settings.get("cookies_browser") == "" and not os.path.exists(_bl.cookies_path())
      and _sp.lbl_yt.text() == t("yt_not_connected") and _sp.cmb_cookies.currentData() == "",
      "YouTube hisobi: 'Chiqish' kukilarni o'chiradi")
check(not _sp.btn_yt.isHidden() and _sp.btn_yt_logout.isHidden() and not _sp.cmb_browser.isHidden(),
      "YouTube hisobi: chiqilgach darhol faqat 'YouTube'ga kirish' ko'rinadi")
# dastur qayta ochilganda (kirilgan holat) ham faqat "Chiqish"
_bl.write_netscape([{"name": "LOGIN_INFO", "value": "x", "domain": ".youtube.com", "path": "/",
                     "expires": 2000000000, "secure": True, "httpOnly": True}], _bl.cookies_path())
ctx.yt_login._done({"browser": "firefox", "name": "Firefox", "path": _bl.cookies_path()})
from ui.settings_page import SettingsPage as _SPc  # noqa: E402
_sp2 = _SPc(win)
check(_sp2.btn_yt.isHidden() and not _sp2.btn_yt_logout.isHidden(), "YouTube hisobi: ochilishda kirilgan - faqat 'Chiqish'")
_sp2.cmb_cookies.setCurrentIndex(_sp2.cmb_cookies.findData(""))   # kukilar qo'lda o'chirildi -> hisob ulanmagan
pump(20)
check(not _sp.btn_yt.isHidden() and _sp.btn_yt_logout.isHidden(),
      "YouTube hisobi: kukilar manbai qo'lda o'zgarsa tugmalar darhol yangilanadi")
_sp2.deleteLater()

# ---------------- Yuklashlar: hajm, tezlik, qolgan vaqt va saralash
from types import SimpleNamespace as _NS  # noqa: E402
from app.downloader import Item as _Item  # noqa: E402
from app.models import ST_DONE as _SD, ST_RUN as _SR, ST_WAIT as _SW  # noqa: E402
from app.rate import fmt_eta as _feta, fmt_size as _fsz  # noqa: E402
from app.models import Track as _Tr  # noqa: E402
import ui.downloads_page as _dpm  # noqa: E402
win.show_page(DOWNLOADS)
_dp = win.downloads
_done = [it for bb in ctx.manager.batches for it in bb.items if it.status == _SD and not bb.zip and it.path]
check(bool(_done) and all(it.size > 0 for it in _done), "Yuklashlar: tayyor fayl hajmi saqlanadi")
_bc = _dp.cards[_done[0].__dict__ and next(bb.id for bb in ctx.manager.batches if _done[0] in bb.items)]
_row = _bc.items[_done[0].track.video_id].text(2)
check(_fsz(_done[0].size) in _row, f"Yuklashlar: tayyor qatorda hajm ko'rinadi ({_row})")
_r1 = _Item(track=_Tr("r1", "Bir", ["A"]), status=_SR)
_r1.meter.update(0, 10 * 1024 * 1024, now=0.0)
_r1.meter.update(2 * 1024 * 1024, 10 * 1024 * 1024, now=1.0)
_det = _dpm.item_detail(_r1)
check(_det == f"2.0 MB / 10.0 MB · 2.0 MB/s · {_feta(4)}", f"Yuklashlar: qatorda hajm/tezlik/qolgan vaqt ({_det})")
_d1 = _Item(track=_Tr("r2", "Ikki", ["A"]), status=_SD, size=6 * 1024 * 1024)
_w1 = _Item(track=_Tr("r3", "Uch", ["A"]), status=_SW)
_br = _dpm.batch_rate(_NS(items=[_r1, _d1, _w1]))
check(_br["estimated"] and _br["total"] == 24 * 1024 * 1024 and _br["done"] == 8 * 1024 * 1024
      and abs(_br["eta"] - 8.0) < 0.01, f"Yuklashlar: partiya bo'yicha umumiy hajm va qolgan vaqt {_br}")
import dataclasses as _dc  # noqa: E402
_fbc = _dpm.BatchCard(_dc.replace(ctx.manager.batches[0], items=[_r1, _d1, _w1], finished=False), ctx.manager)
check("MB/s" in _fbc.stats.text() and "qoldi" in _fbc.stats.text(), f"Yuklashlar: kartada tezlik ({_fbc.stats.text()})")
_fbc.deleteLater()


def _set_sort(k):
    _dp.sort.setCurrentIndex(_dpm.SORTS.index(k))
    pump(20)


_bs = {bb.id: bb for bb in ctx.manager.batches if bb.id in _dp.cards}
_set_sort("old")
check(_dp.card_order() == [x.id for x in sorted(_bs.values(), key=lambda x: x.created)], "Saralash: avval eskilari")
check(ctx.settings.get("dl_sort") == "old", "Saralash: tanlov saqlanadi")
_set_sort("name")
check(_dp.card_order() == [x.id for x in sorted(_bs.values(), key=lambda x: x.name.casefold())], "Saralash: nomi bo'yicha")
_set_sort("big")
_tot = [_dpm.batch_rate(_bs[i])["total"] for i in _dp.card_order()]
_kn = [x for x in _tot if x]
check(_kn == sorted(_kn, reverse=True) and _tot[:len(_kn)] == _kn, f"Saralash: hajmi katta avval {_tot}")
_set_sort("new")
check(_dp.card_order() == [x.id for x in sorted(_bs.values(), key=lambda x: -x.created)], "Saralash: avval yangilari")
_dp._tab(1)
_set_sort("name")
_hn = [_dp.hist.topLevelItem(i).text(1).casefold() for i in range(_dp.hist.topLevelItemCount())]
check(len(_hn) > 1 and _hn == sorted(_hn, key=lambda x: x.strip(" -")), "Saralash: tarix nomi bo'yicha")
check(any(_dp.hist.topLevelItem(i).text(2).endswith("KB") for i in range(_dp.hist.topLevelItemCount())),
      "Tarix: hajm ustuni")
shot("46_history_sorted")
_set_sort("new")
_dp._tab(0)
shot("47_downloads_sizes")
check(all(not _c.toggles for _c in _dp.cards.values() if _c.batch.finished and _c.batch.complete),
      "Yuklashlar: tugagan partiyalarda ⏸ tugmalari yo'q")

# ---------------- Musiqa pleeri (dvigatel - ko'rinmaydigan YouTube sahifasi; bu yerda soxtasi)
from app.models import Track as _Tr  # noqa: E402
_mp = win.player
_q = [_Tr("aaaaaaaaaa1", "Birinchi", ["Artist"]), _Tr("aaaaaaaaaa2", "Ikkinchi", ["Artist"])]
_mp.play_track(_q[0], _q)
_eng = _mp.engine
check(isinstance(_eng, FakeEngine) and _eng.calls[-1] == ("load", "aaaaaaaaaa1") and _mp.sub.text() == t("player_loading"),
      "Mini-pleer: qo'shiq YouTube sahifasida ochiladi (keshga yuklanmaydi)")
_eng.state.emit({"t": 5.2, "d": 200, "paused": False, "ended": False, "ad": False, "err": ""})
check(_mp._playing and _mp.btn_play.property("icon_name") == "pause" and _mp.time.text() == "0:05 / 3:20"
      and _mp.sub.text() == "Artist" and _mp.pos.maximum() == 200, "Mini-pleer: vaqt, davomiylik va ⏸ holati")
_eng.state.emit({"t": 0, "d": 15, "paused": False, "ended": False, "ad": True, "err": ""})
check(_mp.sub.text() == t("player_ad") and _mp.pos.maximum() == 200, "Mini-pleer: reklama paytida 'Reklama…'")
_mp.toggle()
check(_eng.calls[-1] == "pause" and not _mp._playing and _mp.btn_play.property("icon_name") == "play",
      "Mini-pleer: ⏸ bosilsa to'xtaydi")
_mp.toggle()
check(_eng.calls[-1] == "play" and _mp._playing, "Mini-pleer: ▶ bosilsa davom etadi")
_mp.pos.setValue(90)
_mp._seek()
check(_eng.calls[-1] == ("seek", 90), "Mini-pleer: vaqt chizig'i bo'yicha o'tkazish")
_mp.vol.setValue(40)
check(abs(_eng.volume - 0.4) < 1e-6 and ctx.settings.get("volume") == 40, "Mini-pleer: ovoz balandligi")
_eng.ended.emit()
check(_mp.current.video_id == "aaaaaaaaaa2" and _eng.calls[-1] == ("load", "aaaaaaaaaa2"),
      "Mini-pleer: qo'shiq tugasa keyingisi boshlanadi")
_eng.ended.emit()
check(_eng.calls[-1] == "stop" and not _mp._playing, "Mini-pleer: oxirgisi tugasa sahifa bo'shatiladi")
_mp.toggle()
check(_eng.calls[-1] == ("load", "aaaaaaaaaa2"), "Mini-pleer: to'xtagandan keyin ▶ qaytadan ochadi")
_lh = _mp.login_hint
_mp.login_hint = lambda: False
_eng.failed.emit("Video unavailable")
check(_mp.sub.text() == t("player_err", e="Video unavailable") and not _mp._playing, "Mini-pleer: xato tushunarli ko'rsatiladi")
_mp.login_hint = lambda: True
_eng.failed.emit("Video unavailable")
check(_mp.sub.text().endswith(t("player_login_hint")), "Mini-pleer: hisobga kirilmagan bo'lsa kirish maslahati")
check(not _mp.spin.isVisible(), "Mini-pleer: xatoda aylanuvchi belgi to'xtaydi")
_mp.login_hint = _lh
win.open_video(fake_media.media_from_info({"id": "abcdefghij3", "title": "V3", "ie_key": "Youtube",
                                           "url": "https://www.youtube.com/watch?v=abcdefghij3"}))
check(_eng.calls[-1] != "pause", "Mini-pleer: video ochilishi bilan musiqa darhol to'xtatilmaydi")
_mp.play_track(_q[0], _q)
_eng.state.emit({"t": 1, "d": 200, "paused": False, "ended": False, "ad": False, "err": ""})
win.youtube.video_playing.emit(True)
check(_eng.calls[-1] == "pause" and not _mp._playing,
      "Bitta ovoz manbai: YouTube'da video ovoz bilan o'ynasa musiqa pauza")
win.youtube.video_playing.emit(False)
pump(50)
check(_eng.calls[-1] == "pause" and not _mp._playing,
      "Bitta ovoz manbai: video to'xtasa ham pauza qilingan musiqa o'zi davom etmaydi")
_mp.toggle()                                   # foydalanuvchi musiqani o'zi yoqdi
check(_eng.calls[-1] == "play" and _mp._playing, "Bitta ovoz manbai: ▶ bosilsa musiqa davom etadi")
# haqiqiy sahifa: YouTube bo'limida video ovoz bilan o'ynaydi -> musiqa pauza ("play" hodisasi darhol)
yb = win.youtube                               # (oyna oldinroq qayta qurilgan)
yb.open(_web.HOME_URL)
win.show_page(YOUTUBE)
wait(lambda: yb.view.url().toString() == _web.HOME_URL, 20, "web home 2")
_ms = []
yb.media_started.connect(lambda: _ms.append(1))
yb.view.page().runJavaScript("var v=document.getElementById('v'); v.pause(); v.muted=false; v.volume=1; v.play();")
wait(lambda: _ms and _eng.calls[-1] == "pause", 15, "media_started")
check(_ms and _eng.calls[-1] == "pause" and not _mp._playing,
      "Bitta ovoz manbai: ichki brauzerdagi video 'play' hodisasi -> musiqa pauza")
check(win.stack.currentIndex() == YOUTUBE, "Bitta ovoz manbai: YouTube bo'limida turish o'zi musiqani to'xtatmaydi (faqat video)")
win.show_page(HOME)
pump(1500)
check(not _mp._playing and _eng.calls[-1] == "pause", "Bitta ovoz manbai: bo'limdan chiqilsa ham musiqa o'zi yoqilmaydi")
_mp.toggle()
win.show_page(YOUTUBE)
pump(300)
check(_mp._playing, "Musiqa+YouTube: YouTube bo'limiga o'tganda musiqa fonda o'ynab turadi")
_mp.pause()
_n_ms = len(_ms)
yb.view.page().runJavaScript("var v=document.getElementById('v'); v.play();")
wait(lambda: len(_ms) > _n_ms, 15, "video again")
pump(100)
_mp.toggle()                                   # YouTube bo'limida turib musiqani qayta yoqish
check(_eng.calls[-1] == "play" and _mp._playing, "Musiqa+YouTube: YouTube bo'limida ▶ musiqani yoqadi")
_vp = []
wait(lambda: (yb.view.page().runJavaScript("document.getElementById('v').paused", 0, _vp.append), _vp and _vp[-1] is True)[1],
     10, "video paused by music")
check(_vp and _vp[-1] is True, "Musiqa+YouTube: musiqa yoqilsa YouTube'dagi video to'xtaydi")
pump(2500)
check(_mp._playing, "Musiqa+YouTube: video to'xtagach musiqa o'ynashda qoladi")
win.show_page(HOME)

# oldindan tayyorlash, internet kutish, qayta ulanish
_eng.state.emit({"t": 180, "d": 200, "paused": False, "ended": False, "ad": False, "err": ""})
check(("preload", "aaaaaaaaaa2") in _eng.calls, "Mini-pleer: tugashiga 30 s qolganda keyingi qo'shiq tayyorlanadi")
_eng.state.emit({"net": True})
check(_mp.sub.text() == t("player_net"), "Mini-pleer: internet uzilsa 'Internet kutilmoqda'")
_eng.state.emit({"retry": True})
check(_mp.sub.text() == t("player_retry"), "Mini-pleer: qotib qolsa 'Qayta ulanmoqda'")
_eng.state.emit({"t": 181, "d": 200, "paused": False, "ended": False, "ad": False, "err": ""})
check(_mp.sub.text() == "Artist", "Mini-pleer: tiklangach artist nomi qaytadi")

# media tugmalar va tray
win._media_key("toggle")
check(not _mp._playing and _eng.calls[-1] == "pause", "Media tugma: ▶︎⏸ pauza qiladi")
win._media_key("toggle")
check(_mp._playing and _eng.calls[-1] == "play", "Media tugma: ▶︎⏸ davom ettiradi")
win._media_key("next")
check(_mp.current.video_id == "aaaaaaaaaa2", "Media tugma: ⏭ keyingi qo'shiq")
win._media_key("prev")
check(_mp.current.video_id == "aaaaaaaaaa1", "Media tugma: ⏮ oldingi qo'shiq")
check(win.mediakeys is not None and win._tray_menu is not None and win._tray_title.text().startswith("Birinchi")
      and win._tray_toggle.text() == t("tray_pause"), "Tray: menyu (qo'shiq nomi, pauza, keyingi/oldingi)")
_mp.pause()
check(win._tray_toggle.text() == t("tray_play"), "Tray: pauzada 'Ijro etish'")

# oxirgi qo'shiqni eslab qolish
_mp.pos.setRange(0, 200)
_mp._dur = 200
_mp.pos.setValue(77)
_mp.save_state()
_mp2 = _plm.MiniPlayer(ctx.settings)
check(_mp2.restore_state() and _mp2.current.video_id == "aaaaaaaaaa1" and len(_mp2.queue) == 2 and not _mp2._playing
      and _mp2.title.text() == "Birinchi" and _mp2.engine is None, "Oxirgi qo'shiq: tiklandi (o'zi yoqilmaydi)")
_mp2.toggle()
check(_mp2.engine.calls[-1] == ("load", "aaaaaaaaaa1", 77), "Oxirgi qo'shiq: ▶ o'sha joydan (77 s) davom etadi")
_mp2.stop()
_mp2.deleteLater()
_mp.stop()

# ichki brauzerdagi "Kirish" -> Sozlamalardagi YouTube'ga kirish
_ocs = []
win.open_cookie_settings = lambda: _ocs.append(1)
yb.login_requested.emit()
check(_ocs and _t("web_login_hint")[:20] in win.toast_w.text(), "Brauzer: Google kirish o'rniga Sozlamalardagi kirish")
del win.open_cookie_settings

# ---------------- Sozlamalar -> Tozalash
from app.paths import cache_dir as _cd, partial_dir as _pd  # noqa: E402
_orph = os.path.join(_pd(), "smoke_orphan")
os.makedirs(_orph, exist_ok=True)
with open(os.path.join(_orph, "a.part"), "wb") as _f:
    _f.write(b"x" * 300_000)
_cl = win.settings_page
win.show_page(SETTINGS)
_cl.spots = {}
_cl.scan_clean()
wait(lambda: _cl.spots, 10, "clean scan")
check(set(_cl.spots) == {"cache", "web", "partial", "update", "temp"} and _cl.spots["partial"].size >= 300_000
      and _cl.clean_rows["partial"]["btn"].isEnabled() and "partial" in _cl.clean_rows["partial"]["path"].text()
      and _cl.clean_rows["partial"]["size"].text() != _t("clean_scanning"),
      "Tozalash: papka, hajm va o'chirish tugmasi ko'rsatildi")
_cl.show_tab("clean")
pump(100)
shot("46_settings_clean")
_cl.spots = {}
_cl.clean_rows["partial"]["btn"].click()
wait(lambda: _cl.spots, 10, "clean run")
check(not os.path.exists(_orph) and _cl.spots["partial"].size == 0
      and any(n.startswith("qss_") for n in os.listdir(_cd())), "Tozalash: chala fayl o'chdi, mavzu fayllari qoldi")
check(_t("clean_done", size="X").replace("X", "").strip() in _cl.lbl_clean.text(),
      "Tozalash: bo'shatilgan hajm yozildi")

# ---------------- Sozlamalar -> ichki brauzer va pleer, xatolar jurnali
check(_cl.cb_adblock.isChecked() and _cl.cb_sb.isChecked() and _web._cfg["adblock"] and _web._cfg["sponsorblock"]
      and _web._cfg["categories"] == ["sponsor", "selfpromo", "interaction", "music_offtopic"]
      and _cl.sb_cbs["music_offtopic"].isChecked() and not _cl.sb_cbs["intro"].isChecked(),
      "Sozlamalar: reklama bloklash va SponsorBlock standart yoqiq (musiqasiz qismlar bilan)")
_cl.show_tab("web")
shot("48_settings_web")
_cl.sb_cbs["intro"].setChecked(True)
check("intro" in ctx.settings.get("sb_categories") and "intro" in _web._cfg["categories"], "Sozlamalar: SponsorBlock turi tanlandi")
_cl.cb_sb.setChecked(False)
check(not _web._cfg["sponsorblock"] and not _cl.sb_cbs["sponsor"].isEnabled(), "Sozlamalar: SponsorBlock o'chirildi")
_cl.cb_sb.setChecked(True)
_cl.sb_cbs["intro"].setChecked(False)
_cl.cb_adblock.setChecked(False)
check(not ctx.settings.get("adblock") and not _web._cfg["adblock"] and '"ad": false' in _web.guard_source(),
      "Sozlamalar: reklama bloklash o'chirildi (skriptga qo'llandi)")
_cl.cb_adblock.setChecked(True)
import ui.downloads_page as _dpm  # noqa: E402
_opened = []
_orig_open = _dpm.open_folder
_dpm.open_folder = _opened.append
_logp = _cl.log_path()
if os.path.exists(_logp):
    os.remove(_logp)
_cl.open_log()
check(_cl.lbl_log.text() == _t("log_empty") and not _opened, "Xatolar jurnali: bo'sh bo'lsa aytiladi")
from app.paths import append_log as _al  # noqa: E402
_al("smoke test")
_cl.open_log()
check(_opened == [_logp] and _cl.lbl_log.text() == _logp, "Xatolar jurnali: fayl Explorer'da ochiladi")
_dpm.open_folder = _orig_open

# ---------------- O'z ramkamiz (Windows tizim sarlavhasi yo'q)
check(bool(win.windowFlags() & Qt.WindowType.FramelessWindowHint), "Ramka: tizim sarlavhasi o'chirilgan")
win.showNormal()
pump(50)
check(win.win_btns.isVisible() and win.win_btns.btn_max.property("win_icon") == "win_max"
      and all(g.isVisible() for g in win.grips.grips.values()) and win.contentsMargins().left() == 1,
      "Ramka: tugmalar, chet tutqichlari va 1 px chegara")
win.win_btns.btn_max.click()
pump(100)
check(win.isMaximized() and win.win_btns.btn_max.property("win_icon") == "win_restore"
      and not any(g.isVisible() for g in win.grips.grips.values()) and win.contentsMargins().left() == 0,
      "Ramka: yoyish tugmasi -> 'tiklash' belgisi, tutqichlar yashiringan")
shot("45_frame_max")
win.win_btns.btn_max.click()
pump(100)
check(not win.isMaximized(), "Ramka: qayta bosish oynani tiklaydi")

# ---------------- Muammo haqida xabar (1.6.0)
import app.report as _rep  # noqa: E402
_sent = []
_rep._upload = lambda path, body, tok, timeout=20: _sent.append((path, body))
os.environ["YUKLAPRO_REPORT_TOKEN"] = "smoke"
_rep._last_send = 0.0
dlg = win.open_report()
pump(100)
check(dlg.isVisible() and dlg.name.text() == _rep.computer_name(), "Xabar oynasi: ism kompyuter nomi bilan to'ldirilgan")
check(dlg.btn_log.isEnabled(), "Xabar oynasi: error.log bor - 'error.log bilan yuborish' faol")
dlg.grab().save(os.path.join(SHOTS, "50_report_dialog.png"))
dlg.submit(False)
check(dlg.status.text() == _t0("report_need_text") and not _sent, "Xabar: matnsiz oddiy yuborish so'ralmaydi")
dlg.name.setText("Sinovchi")
dlg.text.setPlainText("Qo'shiq yuklanmayapti")
dlg.submit(False)
wait(lambda: dlg.result_state, name="report sent")
check(dlg.result_state == "sent" and len(_sent) == 1 and "Ism: Sinovchi" in _sent[0][1]
      and "Qo'shiq yuklanmayapti" in _sent[0][1] and "error.log" not in _sent[0][1],
      "Xabar: ism va matn yuborildi (logsiz)")
check(ctx.settings.get("report_name") == "Sinovchi", "Xabar: ism eslab qolinadi")
dlg2 = win.open_report()
dlg2.name.setText("")
dlg2.submit(True)
check(_t0("report_wait", n=1)[:10] in dlg2.status.text() and len(_sent) == 1, "Xabar: 1 daqiqada bittadan ko'p emas")
_rep._last_send = 0.0
dlg2.name.setText("")
dlg2.submit(True)
wait(lambda: dlg2.result_state, name="report with log")
check(len(_sent) == 2 and "=== error.log" in _sent[1][1] and "smoke test" in _sent[1][1]
      and dlg2.name.text() == _rep.computer_name(), "Xabar: error.log bilan, ism bo'sh bo'lsa kompyuter nomi")
# ---------------- 1.6.2: rasm/aloqa, Dastur haqida, Nima yangi, yon panel, YouTube Music
_rep._last_send = 0.0
dlg3 = win.open_report()
pump(100)
dlg3.text.setPlainText("Rasm bilan")
check(dlg3.add_image(win.grab().toImage()) and len(dlg3.images) == 1 and dlg3.thumbs.count() == 1,
      "Xabar: oyna rasmi qo'shildi (kichik rasm ko'rinadi)")
dlg3.take_screenshot()
dlg3.take_screenshot()
check(len(dlg3.images) == 3 and not dlg3.btn_shot.isEnabled() and not dlg3.add_image(win.grab().toImage()),
      "Xabar: 3 tadan ortiq rasm qo'shilmaydi")
dlg3.remove_image(0)
check(len(dlg3.images) == 2 and dlg3.btn_shot.isEnabled(), "Xabar: rasmni olib tashlash")
dlg3.contact.setText("salom")
dlg3.submit(False)
check(dlg3.status.text() == _t0("report_bad_contact") and not dlg3.result_state, "Xabar: noto'g'ri aloqa qabul qilinmaydi")
dlg3.contact.setText("+998 90 123 45 67")
dlg3.grab().save(os.path.join(SHOTS, "51_report_images.png"))
_n_sent = len(_sent)
dlg3.submit(False)
wait(lambda: dlg3.result_state, name="report images")
check(len(_sent) == _n_sent + 3 and _sent[-1][0].endswith(".txt") and "Aloqa: +998 90 123 45 67" in _sent[-1][1]
      and isinstance(_sent[-2][1], bytes), "Xabar: 2 rasm va aloqa bilan yuborildi")
check(ctx.settings.get("report_contact") == "+998 90 123 45 67", "Xabar: aloqa eslab qolinadi")
os.environ.pop("YUKLAPRO_REPORT_TOKEN")

from ui.about_dialog import AUTHOR as _AUTH  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel, QTextBrowser  # noqa: E402
from app.paths import APP_VERSION  # noqa: E402
ab = win.open_about()
pump(100)
check(ab.isVisible() and set(ab.links) == {"telegram", "instagram", "tiktok"}
      and all("amanbayoff" in u for _b, u in ab.links.values()), "Dastur haqida: 3 ta ijtimoiy tarmoq havolasi")
_abt = " ".join(w.text() for w in ab.findChildren(QLabel))
check(_AUTH in _abt and APP_VERSION in _abt, "Dastur haqida: muallif va versiya")
ab.grab().save(os.path.join(SHOTS, "52_about.png"))
ab.close()
QTest.mouseClick(win.logo_text, Qt.MouseButton.LeftButton)
pump(50)
check(win._about_dlg is not ab and win._about_dlg.isVisible(), "Dastur haqida: logotip bosilsa ochiladi")
win._about_dlg.close()

ctx.settings.set("last_seen_version", "1.6.0")
nw = win.open_whats_new()
pump(100)
check(nw is not None and APP_VERSION in nw.findChild(QTextBrowser).toPlainText()
      and "1.6.1" in nw.findChild(QTextBrowser).toPlainText(), "Nima yangi: o'tkazilgan versiyalar ham ko'rsatiladi")
check(ctx.settings.get("last_seen_version") == APP_VERSION, "Nima yangi: ko'rilgan versiya eslab qolinadi")
nw.grab().save(os.path.join(SHOTS, "53_whats_new.png"))
nw.close()
check(win.open_whats_new() is None, "Nima yangi: ikkinchi marta o'zi chiqmaydi")
nw2 = win.open_whats_new(force=True)
check(nw2 is not None, "Nima yangi: Sozlamalardagi tugma bilan ochiladi")
nw2.close()

win.show_page(HOME)
pump(50)
check(win.side.isVisible() and win.sidebar.open, "Yon panel: standart ochiq")
from ui.main_window import RAIL_W as _RAIL  # noqa: E402
win.btn_menu.click()
wait(lambda: win.side.width() <= win.sidebar.rail, 3, "sidebar close")
pump(50)
_navs = list(win.nav_btns.values())
check(win.side.isVisible() and win.side.width() == win.sidebar.rail > 0 and ctx.settings.get("sidebar_open") is False
      and not win.sidebar.edge.isVisible(), "Yon panel: ☰ bilan tor ustunga yig'ildi, holat saqlandi")
check(all(b.text() == "" and b.toolTip() and b.isVisible() and not b.icon().isNull()
          and b.geometry().right() <= win.side.width() for b in _navs) and win.logo_icon.isVisible()
      and not win.logo_text.isVisible(), "Yon panel: yig'ilganda faqat belgilar (nomlari maslahatda)")
win.grab().save(os.path.join(SHOTS, "54_sidebar_closed.png"))
_sx = win.side.height() - 40      # ustunning bo'sh pastki qismi
QTest.mousePress(win.side, Qt.MouseButton.LeftButton, pos=QPoint(10, _sx))
QTest.mouseMove(win.side, QPoint(100, _sx))
QTest.mouseRelease(win.side, Qt.MouseButton.LeftButton, pos=QPoint(100, _sx))
wait(lambda: win.side.width() >= win.sidebar.width, 3, "sidebar open")
pump(50)
check(all(b.text().strip() for b in _navs) and win.logo_text.isVisible(), "Yon panel: ochilganda nomlar qaytdi")
check(win.sidebar.open and win.side.isVisible(), "Yon panel: tor ustundan o'ngga surilsa ochiladi")

# ---------------- 1.8.0: YouTube Music yo'q; "Brauzer" bo'limi (yorliqlar, xatcho'plar, internet uzilishi,
# fayl yuklash, qidiruv tizimi), PiP, sarlavha tugmalari, Sozlamalar -> Brauzer
import http.server as _hs  # noqa: E402
import socket as _sock  # noqa: E402
import threading as _thr  # noqa: E402
import ui.browser as _brm  # noqa: E402
import ui.main_window as _mw18  # noqa: E402
from app import bookmarks as _bmk  # noqa: E402
from app.i18n import STRINGS as _STR  # noqa: E402
from ui.main_window import BROWSER  # noqa: E402

_SITE18 = tempfile.mkdtemp()
for _n, _title in (("p1", "Sahifa bir"), ("p2", "Sahifa ikki"), ("p3", "Sahifa uch")):
    with open(os.path.join(_SITE18, _n + ".html"), "w", encoding="utf-8") as _f:
        _f.write(f'<html><head><title>{_title}</title></head><body><h1>{_title}</h1>'
                 f'<a id="a" href="/p2.html">keyingi</a></body></html>')
_DL_DATA = os.urandom(200_000)


class _H18(_hs.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=_SITE18, **k)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/dl"):
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Disposition", 'attachment; filename="hujjat.zip"')
            self.send_header("Content-Length", str(len(_DL_DATA)))
            self.end_headers()
            self.wfile.write(_DL_DATA)
            return
        super().do_GET()


def _serve(port=0):
    s = _hs.ThreadingHTTPServer(("127.0.0.1", port), _H18)
    _thr.Thread(target=s.serve_forever, daemon=True).start()
    return s


_srv18 = _serve()
_B = f"http://127.0.0.1:{_srv18.server_address[1]}"

check(not hasattr(_mw18, "YTMUSIC") and not hasattr(win, "ytmusic") and "nav_ytmusic" not in _STR
      and not hasattr(_web, "MUSIC_HOME_URL") and BROWSER in win.nav_btns, "YouTube Music bo'limi olib tashlandi, 'Brauzer' bor")
win.show_page(BROWSER)
pump(100)
_br = win.browser
_c = _br.current()
check(win.stack.currentWidget() is _br and _br.tab_count() == 1 and _c is not None and _c._start_on
      and _c.view is None and win.search.placeholderText() == _t0("browser_search_ph"),
      "Brauzer: birinchi yorliq - xatcho'plar sahifasi (WebEngine hali ochilmaydi)")
_sp = _c.start
check([x.url for x in _sp.tiles] == [b["url"] for b in _bmk.DEFAULTS] and _sp.tiles[0].btn_left.isEnabled() is False
      and _sp.tiles[-1].btn_right.isEnabled() is False, "Bosh sahifa: standart xatcho'p plitkalari (YouTube, OK, VK...)")
shot("70_browser_start")
_sp.tiles[0].btn_right.click()
pump(50)
check([x.url for x in _sp.tiles][:2] == ["https://ok.ru/", "https://www.youtube.com/"] and ctx.settings.get("bookmarks_set"),
      "Bosh sahifa: plitka o'ngga surildi va saqlandi")
_sp.tiles[-1].btn_del.click()
pump(50)
check(len(_sp.tiles) == len(_bmk.DEFAULTS) - 1 and "https://www.tiktok.com/" not in [x.url for x in _sp.tiles],
      "Bosh sahifa: plitka olib tashlandi")
_opened = []
_sp.on_open, _orig_on_open = _opened.append, _sp.on_open
QTest.mouseClick(_sp.tiles[0], Qt.MouseButton.LeftButton)
check(_opened == ["https://ok.ru/"], "Bosh sahifa: plitka bosilsa sayt ochiladi")
_sp.on_open = _orig_on_open
ctx.settings.set("bookmarks_set", False)

# manzil satri, sarlavha, ☆ xatcho'p
_c.address.setText(_B + "/p1.html")
_c._address_entered()
wait(lambda: _c.view is not None and _c.view.title() == "Sahifa bir" and not _c._big, 20, "browser p1")
pump(200)
_ti = _br._index(_c)
check(_c.view.url().toString() == _B + "/p1.html" and _br.bar.tabText(_ti) == "Sahifa bir"
      and _c.stack.currentWidget() is _c.view, "Brauzer: manzil satridan sahifa ochildi, yorliq nomi = sahifa sarlavhasi")
check(_c.btn_star.isEnabled() and _c.btn_star.property("icon_name") == "star", "Brauzer: ☆ (xatcho'pda yo'q)")
_c.btn_star.click()
check(_bmk.is_bookmarked(ctx.settings, _B + "/p1.html") and _c.btn_star.property("icon_name") == "star_on"
      and _c.btn_star.toolTip() == _t0("bm_remove"), "Xatcho'p: ☆ bosilsa qo'shildi (★)")
check(_bmk.load(ctx.settings)[-1] == {"title": "Sahifa bir", "url": _B + "/p1.html"}, "Xatcho'p: nomi sahifa sarlavhasi")
_c.btn_star.click()
check(not _bmk.is_bookmarked(ctx.settings, _B + "/p1.html") and _c.btn_star.property("icon_name") == "star",
      "Xatcho'p: qayta bosilsa olib tashlandi")
# "Yuklab olish": oddiy sahifada o'chiq va maslahat (yt-dlp ekstraktori yo'q - fonda tekshiriladi)
wait(lambda: _web.page_downloadable(_B + "/p1.html") is not None, 60, "extractor check")
pump(100)
check(_web.page_downloadable(_B + "/p1.html") is False and not _c.btn_dl.isEnabled()
      and _c.btn_dl.toolTip() == _t0("web_dl_disabled_tip"), "Yuklab olish: video yo'q sahifada o'chiq + maslahat")
# qidiruv tizimi (Sozlamalar) - yuqoridagi qidiruv satri
_old_yx = _web.SEARCH_URLS["yandex"]
_web.SEARCH_URLS["yandex"] = _B + "/p2.html?q="       # internetsiz: "Yandex" o'rniga lokal sahifa
ctx.settings.set("search_engine", "yandex")
win.search.setText("salom dunyo")
win._do_search()
wait(lambda: _c.view.title() == "Sahifa ikki", 20, "browser search")
check(_c.url() == _B + "/p2.html?q=salom+dunyo", "Brauzer: matn tanlangan qidiruv tizimida qidiriladi: " + _c.url())
_web.SEARCH_URLS["yandex"] = _old_yx
ctx.settings.set("search_engine", "google")
check(_web.to_url("salom", "google").startswith("https://www.google.com/search?q=salom"), "Qidiruv tizimi: Google")

# yorliqlar: +, yangi oyna so'rovi - yangi yorliq, ko'pi bilan MAX_TABS, yopish
_br.btn_new.click()
pump(100)
check(_br.tab_count() == 2 and _br.current() is not _c and _br.current()._start_on, "Yorliqlar: + yangi yorliq (xatcho'plar)")
_br.bar.setCurrentIndex(_br._index(_c))
pump(50)
_c.view.page().open_requested.emit(QUrl(_B + "/p3.html"))
pump(100)
_c3 = _br.current()
check(_br.tab_count() == 3 and _c3 is not _c and _c3.url() == _B + "/p3.html",
      "Yorliqlar: yangi oyna so'rovi (target=_blank) - yangi yorliqda")
wait(lambda: _c3.view is not None and _c3.view.title() == "Sahifa uch", 20, "tab3")
_old_max = _brm.MAX_TABS
_brm.MAX_TABS = 3
_br.add_tab(_B + "/p1.html")
pump(100)
check(_br.tab_count() == 3 and _br.current() is _c3 and _c3.url() == _B + "/p1.html"
      and win.toast_w.text() == _t0("browser_tabs_limit", n=3), "Yorliqlar: chegaradan oshsa - joriy yorliqda ochiladi")
_brm.MAX_TABS = _old_max
# fondagi yorliq uxlaydi (Frozen/Discarded), tanlanganda uyg'onadi
_old_fr, _old_dc = _brm.FREEZE_S, _brm.DISCARD_S
_brm.FREEZE_S, _brm.DISCARD_S = 0, 3600
_br._sleep_idle()
_LS18 = type(_c.view.page().lifecycleState())
check(_c.view.page().lifecycleState() == _LS18.Frozen and _c3.view.page().lifecycleState() == _LS18.Active
      and not _c.timer.isActive(), "Yorliqlar: fondagisi uxladi (Frozen), joriysi faol")
_brm.DISCARD_S = 0
_br._sleep_idle()
check(_c.view.page().lifecycleState() == _LS18.Discarded, "Yorliqlar: uzoq fonda - Discarded (xotira bo'shaydi)")
_brm.FREEZE_S, _brm.DISCARD_S = _old_fr, _old_dc
_br.bar.setCurrentIndex(_br._index(_c))
pump(100)
check(_c.view.page().lifecycleState() == _LS18.Active and _c.timer.isActive(), "Yorliqlar: tanlanganda uyg'ondi")
wait(lambda: _c.view.title() == "Sahifa ikki", 20, "woken tab reload")
_n18 = _br.tab_count()
_br.close_tab(_br._index(_c3))
pump(100)
check(_br.tab_count() == _n18 - 1 and _c3 not in _br.tabs and _br.bar.count() == _br.stack.count() == _br.tab_count(),
      "Yorliqlar: × yopildi (yorliq ham, sahifa ham)")
while _br.tab_count() > 1:
    _br.close_tab(_br.bar.count() - 1)
pump(50)
_last = _br.current()
_br.close_tab(0)
pump(50)
check(_br.tab_count() == 1 and _last._start_on, "Yorliqlar: oxirgisi yopilmaydi - bosh sahifaga qaytadi")

# internet uzilishi: o'z xabarimiz + "Qayta urinish", internet qaytsa o'zi ochiladi; sahifa yiqilishi
_c = _br.current()
_s = _sock.socket()
_s.bind(("127.0.0.1", 0))
_port = _s.getsockname()[1]
_s.close()
_dead = f"http://127.0.0.1:{_port}/p1.html"
_c.open(_dead)
wait(lambda: _c._err_kind == "net", 20, "offline overlay")
check(_c._err_kind == "net" and _c.stack.currentWidget() is _c.err_w and _c.net_timer.isActive()
      and _c.err_title.text() == _t0("web_err_net_title") and _c.btn_err_retry.isVisible(),
      "Internet yo'q: sahifa o'rnida o'z xabarimiz va 'Qayta urinish'")
shot("71_browser_offline")
_c.btn_err_retry.click()
wait(lambda: _c._err_kind == "net" and _c.stack.currentWidget() is _c.err_w, 20, "retry fails again")
check(_c._err_kind == "net", "Qayta urinish: internet hali yo'q - xabar qaytadi")
_srv_late = _serve(_port)
_c._net_result(True)                         # fonda tekshiruv: "internet qaytdi"
wait(lambda: _c.view.title() == "Sahifa bir" and not _c._err_kind, 20, "back online")
check(not _c._err_kind and _c.stack.currentWidget() is _c.view and not _c.net_timer.isActive(),
      "Internet qaytdi: sahifa o'zi qayta ochildi")
from PySide6.QtWebEngineCore import QWebEnginePage as _QWP  # noqa: E402
_c._render_died(_QWP.RenderProcessTerminationStatus.CrashedTerminationStatus, 11)
check(_c._err_kind == "crash" and _c.stack.currentWidget() is _c.err_w and not _c.err_state.isVisible(),
      "Sahifa yiqildi: o'z xabarimiz")
_c.reload()
wait(lambda: not _c._err_kind and _c.view.title() == "Sahifa bir", 20, "crash reload")
check(not _c._err_kind and _c.stack.currentWidget() is _c.view, "Sahifa yiqildi: 'Qayta urinish' bilan qayta ochildi")
_srv_late.shutdown()

# oddiy fayl yuklash (downloadRequested): "Yuklashlar" sahifasida karta + tarix
_c.open(_B + "/dl/file")
_wc = None
wait(lambda: win.downloads.web_card is not None and win.downloads.web_card.reqs, 20, "web download start")
_wc = win.downloads.web_card
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as _DR  # noqa: E402
wait(lambda: _wc is not None and _wc.reqs and _wc.reqs[0].state() == _DR.DownloadState.DownloadCompleted, 30, "web dl")
_dpath = os.path.join(win.manager.out_dir(), "hujjat.zip")
check(_wc is not None and os.path.isfile(_dpath) and open(_dpath, "rb").read() == _DL_DATA,
      "Brauzer: fayl yuklash papkasiga yuklandi (hujjat.zip)")
pump(100)
_row = _wc.tree.topLevelItem(0) if _wc is not None else None
check(_row is not None and _row.text(0) == "hujjat.zip" and _row.text(1).startswith(_t0("st_done"))
      and _wc.btns[id(_wc.reqs[0])].property("icon_name") == "folder", "Yuklashlar: brauzer fayli kartada (Tayyor)")
check(any(x["path"] == _dpath for x in ctx.history.recent(50)), "Brauzer fayli tarixga yozildi")
win.show_page(DOWNLOADS)
pump(150)
shot("72_downloads_web_files")
_c.open(_B + "/dl/file")
wait(lambda: len(_wc.reqs) == 2 and _wc.reqs[0].state() == _DR.DownloadState.DownloadCompleted, 30, "web dl 2")
check(len(_wc.reqs) == 2 and _wc.reqs[0].downloadFileName() != "hujjat.zip", "Brauzer: bir xil nomli fayl yangi nom bilan")
_wc.clear_finished()
check(not _wc.reqs and not _wc.isVisible(), "Yuklashlar: tugagan brauzer fayllari tozalandi")

# PiP (YouTube videosi kichik oynada)
from ui.pip import PipWindow  # noqa: E402
_web.EMBED_URL = QUrl.fromLocalFile(fake_media.HOME_FILE).toString() + "?v={id}&t={t}"   # internetsiz
win.show_page(BROWSER)
_c.open(QUrl.fromLocalFile(fake_media.HOME_FILE).toString())
wait(lambda: not _c._big, 20, "pip host page")
_c.url = lambda: "https://www.youtube.com/watch?v=abcdefghijk"     # PiP faqat YouTube videosi uchun
_c._playing = True
_c._sync_pip_btn()
check(_c.btn_pip.isVisible(), "PiP: tugma YouTube videosi o'ynayotganda ko'rinadi")
_c.btn_pip.click()
wait(lambda: _c.pip is not None and _c.pip.isVisible(), 10, "pip open")
_pip = _c.pip
check(_pip is not None and _pip.isVisible() and _pip.vid == "abcdefghijk"
      and bool(_pip.windowFlags() & Qt.WindowType.WindowStaysOnTopHint), "PiP: kichik doim ustida oyna ochildi")
if _pip is not None:
    check(abs((_pip.view.height()) * 16 / 9 - _pip.view.width()) < 8, f"PiP: 16:9 ({_pip.view.size().toTuple()})")
    _pc = []
    _pip.closed.connect(lambda *a: _pc.append(a))
    _pip.btn_back.click()
    pump(100)
    check(_pc and _pc[0][0] == "abcdefghijk" and _pc[0][2] is True and not _pip.isVisible(),
          "PiP: 'Sahifaga qaytish' - oyna yopildi, sahifa o'sha joydan davom etadi")
    _c.btn_pip.click()
    wait(lambda: _pip.isVisible(), 10, "pip reopen")
del _c.url
_c._playing = False
_ptab = _c
_br.add_tab(_web.START_URL)
_br.close_tab(_br._index(_ptab))
pump(100)
check(_ptab.pip is None and (_pip is None or not _pip.isVisible()), "PiP: yorliq yopilsa PiP ham yopiladi")
_p2 = PipWindow()
_p2.open_video("abcdefghijk", 3, "Sinov")
pump(100)
_p2.close()
check(not _p2.isVisible(), "PiP: Alt+F4 bilan yopiladi")
_p2.shutdown()
import shiboken6 as _shb  # noqa: E402
from PySide6.QtCore import QEvent as _QEv  # noqa: E402
QCoreApplication.sendPostedEvents(None, _QEv.Type.DeferredDelete)    # exec() yo'q: deleteLater shu yerda
check(not _shb.isValid(_p2) and (_pip is None or not _shb.isValid(_pip)) and not _shb.isValid(_ptab)
      and not _shb.isValid(_c3), "Xotira: yopilgan yorliqlar va PiP oynalari o'chirildi (sahifalari bilan)")

# sarlavha tugmalari: YouTube/Brauzer - "Yig'ish"; boshqa bo'limlarda (ijro bo'lsa) - "Mini-pleer"
_pl = win.player
_pl.play_track(_Track(video_id="own2", title="Yana o'zimniki", artists=["Bojalar"]), [])
pump(50)
_wb = win.win_btns
_rules = []
for _idx in (HOME, YOUTUBE, BROWSER, DOWNLOADS, SETTINGS):
    win.show_page(_idx)
    pump(30)
    _rules.append((_idx, _wb.btn_mini.isVisible(), _wb.btn_min.isVisible()))
check(_rules == [(HOME, True, False), (YOUTUBE, False, True), (BROWSER, False, True), (DOWNLOADS, True, False),
                 (SETTINGS, True, False)], f"Sarlavha: bo'limga qarab Yig'ish / Mini-pleer {_rules}")
_cur_tr, _pl.current = _pl.current, None
win.show_page(HOME)
pump(30)
check(not _wb.btn_mini.isVisible() and _wb.btn_min.isVisible(), "Sarlavha: pleerda qo'shiq yo'q - Yig'ish")
_pl.current = _cur_tr
win._sync_mini_btn()

# Sozlamalar -> Brauzer: bosh sahifa, qidiruv tizimi, ma'lumotlarni tozalash
win.show_page(BROWSER)
_br.current().btn_settings.click()
pump(100)
_spg = win.settings_page
check(win.stack.currentWidget() is _spg and _spg.current_tab() == "web" and _spg.ed_home.isVisible()
      and [_spg.cmb_engine.itemData(i) for i in range(_spg.cmb_engine.count())] == ["google", "yandex", "duckduckgo"],
      "Sozlamalar -> Brauzer: ⚙ tugmasi ochadi (bosh sahifa, qidiruv tizimi)")
shot("73_settings_browser")
_spg.cmb_engine.setCurrentIndex(2)
check(ctx.settings.get("search_engine") == "duckduckgo", "Sozlamalar: qidiruv tizimi saqlandi")
_spg.cmb_engine.setCurrentIndex(0)
_spg.ed_home.setText("example.com")
_spg.ed_home.editingFinished.emit()
check(ctx.settings.get("browser_home") == "https://example.com" and _br.current().home == "https://example.com",
      "Sozlamalar: brauzer bosh sahifasi")
_spg.ed_home.setText("")
_spg.ed_home.editingFinished.emit()
check(ctx.settings.get("browser_home") == "" and _br.current().home == _web.START_URL, "Sozlamalar: bo'sh - xatcho'plar sahifasi")
_cc, _asks = [], []
_orig_cc, _orig_ask18 = _web.clear_cookies, _mw18.ask
_web.clear_cookies = lambda: _cc.append(1)
_mw18.ask = lambda *a: (_asks.append(a[2]), False)[1]
_spg.btn_clear_cookies.click()
check(_asks == [_t0("browser_clear_cookies_q")] and not _cc, "Kukilarni tozalash: ogohlantirish, 'Yo'q' - tozalanmaydi")
_mw18.ask = lambda *a: True
_spg.btn_clear_cookies.click()
pump(50)
check(_cc == [1] and win.toast_w.text() == _t0("browser_cleared"), "Kukilarni tozalash: 'Ha' - tozalandi")
_web.clear_cookies, _mw18.ask = _orig_cc, _orig_ask18
_spg.btn_clear_cache.click()
_spg.btn_clear_hist.click()
pump(50)
check(win.toast_w.text() == _t0("browser_cleared") and not _br.current().btn_back.isEnabled(),
      "Kesh va tarixni tozalash")
win.show_page(HOME)
pump(100)

# ---------------- Mini-pleer (sarlavhadagi tugma)
win.show_page(HOME)
pump(50)
_bm = win.win_btns.btn_mini
check(_bm.isVisible() and _bm.toolTip() == _t("mini_open"), "Mini-pleer: sarlavhada tugma (ijro bor)")
win.show_page(YOUTUBE)
pump(50)
check(not _bm.isVisible() and win.win_btns.btn_min.isVisible(), "Mini-pleer: YouTube bo'limida tugma yashirin (Yig'ish bor)")
_yv18 = win.youtube.view
win.show_page(HOME)
pump(50)
_pl.engine.state.emit({"t": 3, "d": 200, "paused": False})
_pl.engine.calls.clear()
_bm.click()
pump(200)
_mini = win.mini
# yengil fon rejimi: sahifalar uxlaydi, musiqa o'ynayveradi, pleer bo'shatilmaydi
check(win.bg.active and win.bg.light and _pl.is_playing and "stop" not in _pl.engine.calls
      and not win.youtube.timer.isActive() and all(not p.timer.isActive() for p in win.browser.tabs),
      "Mini-pleer: yengil fon rejimi (sahifalar uxladi, musiqa o'ynayapti)")
if _yv18 is not None:
    check(_yv18.page().lifecycleState() == type(_yv18.page().lifecycleState()).Discarded,
          "Mini-pleer: YouTube sahifasi Discarded (xotira bo'shadi)")
_pl.pause()
pump(50)
check(not win.bg.idle.isActive(), "Mini-pleer: pauzada ham pleer bo'shatilmaydi (taymer yo'q)")
win.bg._idle()
check(not win.bg.player_released and "stop" not in _pl.engine.calls, "Mini-pleer: pleer sahifasi bo'shatilmadi")
_pl.resume()
pump(50)
check(_mini is not None and _mini.isVisible() and not win.isVisible(), "Mini-pleer: asosiy oyna yashirildi, mini oyna ochildi")
_fl = _mini.windowFlags()
check(bool(_fl & Qt.WindowType.WindowStaysOnTopHint) and bool(_fl & Qt.WindowType.FramelessWindowHint),
      "Mini-pleer: ramkasiz, doim ustida")
_ag = _mini.screen().availableGeometry()
_mg = _mini.frameGeometry()
check(_ag.contains(_mg) and _ag.right() - _mg.right() < 40 and _ag.bottom() - _mg.bottom() < 40,
      f"Mini-pleer: ekranning o'ng pastida ({_mg.getRect()} / {_ag.getRect()})")
check(_mini.title.full_text() == "Yana o'zimniki" and _mini.sub.full_text() == "Bojalar", "Mini-pleer: qo'shiq nomi va ijrochi")
_was = _pl.is_playing
_mini.btn_play.click()
pump(100)
check(_pl.is_playing != _was and _mini.btn_play.property("icon_name") == ("pause" if _pl.is_playing else "play"),
      "Mini-pleer: ⏯ pleerni boshqaradi va belgi yangilanadi")
_mini.btn_play.click()
pump(100)
check(_pl.is_playing == _was, "Mini-pleer: ⏯ qayta bosildi")
_mini.btn_stop.click()
pump(100)
check(not _pl.is_playing and _mini.btn_play.property("icon_name") == "play", "Mini-pleer: ⏹ to'xtatadi")
check(_mini.btn_next.isEnabled() == _pl.btn_next.isEnabled() and _mini.btn_prev.isEnabled(),
      "Mini-pleer: ⏮/⏭ holati pleer bilan bir xil")
_q = []
_mini.quit_requested.disconnect(win.quit_app)      # testda dastur yopilmasin
_mini.quit_requested.connect(lambda: _q.append(1))
_mini.btn_quit.click()
check(_q == [1] and _mini.btn_quit.toolTip() == _t("quit_app"), "Mini-pleer: 'Dasturdan chiqish' tugmasi")
_mini.quit_requested.disconnect()
_mini.quit_requested.connect(win.quit_app)
_mini.btn_restore.click()
pump(200)
check(win.isVisible() and not _mini.isVisible(), "Mini-pleer: to'liq oynaga qaytish")
check(not win.bg.active and not win.bg.light and win.youtube.timer.isActive(), "Mini-pleer: qaytganda fon rejimidan chiqildi")
if _yv18 is not None:
    check(_yv18.page().lifecycleState() == type(_yv18.page().lifecycleState()).Active, "Mini-pleer: YouTube sahifasi uyg'ondi")
_bm.click()
pump(200)
_mini.close()                                      # Alt+F4: dastur ko'rinmay qolmasin
pump(200)
check(win.isVisible() and not _mini.isVisible(), "Mini-pleer: oyna yopilsa (Alt+F4) to'liq oyna qaytadi")
_pl.stop()
win.show_page(HOME)

# ---------------- Fonda ishlash (1.6.0)
check("run_in_background" in win.settings_page.cbs and win.settings_page.cbs["run_in_background"].isChecked(),
      "Sozlamalar: 'Yopganda fonda ishlash' (standart yoqiq)")
win.can_background = lambda: True          # offscreen'da tizim tepsisi yo'q
from ui.images import ImageLoader as _IL  # noqa: E402
win.show_page(YOUTUBE)
pump(300)
win.player.play_track(_Track(video_id="bg1", title="Fon qo'shig'i", artists=["Bojalar"]), [])
eng = win.player.engine
eng.state.emit({"t": 5, "d": 200, "paused": False})
pump(50)
eng.calls.clear()
win.close()
pump(200)
check(win.isHidden() and win.bg.active and not getattr(win, "_closing", False),
      "Fon: oyna yopilganda dastur fonga o'tdi (yopilmadi)")
check(win.player.is_playing and "stop" not in eng.calls, "Fon: musiqa o'ynashda davom etadi")
check(not win.youtube.timer.isActive() and len(_IL.instance().cache) == 0, "Fon: YouTube bo'limi uxladi, rasm keshi bo'shadi")
_yv = win.youtube.view
if _yv is not None:
    _LS = type(_yv.page().lifecycleState())
    check(_yv.page().lifecycleState() == _LS.Discarded, "Fon: YouTube sahifasi Discarded (xotira bo'shaydi)")
check(win.bg.trims >= 1, "Fon: xotira qisqartirildi")
win.player.pause()
pump(50)
check(win.bg.idle.isActive(), "Fon: pauzada pleer sahifasini yopish taymeri")
win.bg._idle()
check(win.bg.player_released and eng.calls[-1] == "stop", "Fon: uzoq pauzada pleer sahifasi yopildi")
eng.calls.clear()
win.player.resume()
check(eng.calls and eng.calls[0][:2] == ("load", "bg1"), "Fon: ▶ bosilsa qo'shiq o'sha joydan qayta ochiladi")
win.player.pause()
win.bring_to_front()
pump(300)
check(win.isVisible() and not win.bg.active and win.youtube.timer.isActive(), "Fon: tray'dan oyna qaytdi, hammasi tiklandi")
if _yv is not None:
    check(_yv.page().lifecycleState() == _LS.Active, "Fon: YouTube sahifasi yana faol")
win.show_page(HOME)

# ---------------- Moslashuvchan oyna (UI-2): har o'lchamda hammasi ko'rinadi, sahifa aylanmaydi
import layout_check as _LC  # noqa: E402
from ui import scale as _scl  # noqa: E402
from ui.settings_page import TABS as _STABS  # noqa: E402
_scales = {}
for _w, _h in ((2560, 1440), (800, 550), (1920, 1080), (1280, 800)):
    win.showNormal()
    win.resize(_w, _h)
    pump(400)
    _scales[_w] = _scl.factor()
    _bad = []
    for _idx in (HOME, DOWNLOADS, LINKS, SETTINGS):
        win.show_page(_idx)
        for _tab in (_STABS if _idx == SETTINGS else (None,)):
            if _tab:
                win.settings_page.show_tab(_tab)
            pump(120)
            _bad += [f"{_idx}/{_tab}: {x}" for x in _LC.problems(win, win.stack.currentWidget())]
            _mb = win.win_btns.btn_mini
            if _mb.isVisible() and not win.centralWidget().rect().contains(_LC.rect_in(_mb, win.centralWidget())):
                _bad.append(f"{_idx}: mini-pleer tugmasi oynadan chiqdi")
    _bad += [] if win.win_btns.btn_mini.isVisible() == win.player.has_media() else ["mini-pleer tugmasi holati"]
    win.grab().save(os.path.join(SHOTS, f"60_adaptive_{_w}.png"))
    check(win.size().width() == _w and not _bad, f"Moslashuvchan oyna {_w}x{_h} (masshtab {_scl.factor()}): "
          + ("hammasi joyida" if not _bad else "; ".join(_bad[:4])))
check(_scales[800] == _scl.MIN_SCALE and _scales[800] < _scales[1280] < _scales[1920] < _scales[2560],
      f"Moslashuvchan oyna: kattalashganda masshtab o'sadi {_scales}")
win.resize(800, 550)
pump(400)
win.show_page(HOME)
pump(100)
_rows_small = win.home.panel.view.viewport().height()
win.sidebar.set_open(False, animate=False)
pump(400)
check(not _LC.problems(win, win.home) and win.side.width() == win.sidebar.rail,
      "Moslashuvchan oyna: 800x550 da yon panel yig'ilgan holda ham joyida")
win.sidebar.set_open(True, animate=False)
win.resize(1366, 860)
pump(400)
check(win.home.panel.view.viewport().height() > _rows_small, "Moslashuvchan oyna: katta oynada ro'yxatga ko'proq joy")

import ui.main_window as _mwm  # noqa: E402
_mwm.ask = lambda *a: True   # yuklashlar bo'lsa so'raladi - sinovda "Ha"
win.quit_app()
pump(50)
check(getattr(win, "_closing", False) and not win.isVisible() and not win.bg.active,
      "Dasturdan chiqish: oyna to'liq yopildi (fonga emas)")
print(f"\n{len(CHECKS) - len(FAILS)}/{len(CHECKS)} tekshiruv o'tdi. Skrinshotlar: {SHOTS}")
sys.exit(1 if FAILS else 0)
