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

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, Signal  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.config import Settings  # noqa: E402
from app.downloader import DownloadManager  # noqa: E402
from app.history import History  # noqa: E402
from app.i18n import set_language  # noqa: E402
from app.ytm import YTM  # noqa: E402
from app.i18n import STRINGS as _STR, t as _t0  # noqa: E402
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


def pick(cmb, data):
    """Foydalanuvchi ro'yxatdan tanlagandek (setCurrentIndex o'zi activated yubormaydi)."""
    i = cmb.findData(data)
    assert i >= 0, data
    cmb.setCurrentIndex(i)
    cmb.activated.emit(i)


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

from ui.main_window import ARTIST, DOWNLOADS, HOME, LINKS, SEARCH, SETTINGS, MainWindow  # noqa: E402
import fake_media  # noqa: E402,F401  (app.media funksiyalarini soxtasiga almashtiradi)


class FakeEngine(QObject):
    """Musiqa pleeri dvigateli (StreamAudio) soxtasi: chaqiruvlar yoziladi, holat qo'lda yuboriladi."""
    state = Signal(dict)
    ended = Signal()
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vid, self.want, self.volume, self.calls = "", False, 1.0, []

    def load(self, vid, url=None, start=0):
        self.vid, self.want, self.url = vid, True, url
        self.calls.append(("load", vid, start) if start else ("load", vid))

    def preload(self, vid, url=None):
        self.calls.append(("preload", vid))

    def play(self):
        self.want = True
        self.calls.append("play")

    def pause(self):
        self.want = False
        self.calls.append("pause")

    def seek(self, sec):
        self.calls.append(("seek", sec))

    def set_volume(self, v):
        self.volume = v

    def stop(self):
        self.vid, self.want = "", False
        self.calls.append("stop")

    release = stop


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
check([win.home.cmb_country.itemData(i) for i in range(win.home.cmb_country.count())] == ["UZ", "KZ", "RU"]
      and win.home.cmb_country.currentData() == "UZ", "Bosh sahifa: davlat tanlash")
pick(win.home.cmb_country, "RU")
wait(lambda: "chart" in win.home.src.text() and win.home.panel.model.rows, name="ru charts")
check("YouTube Music chart" in win.home.src.text(), "RU: get_charts ishladi")
check(win.home.artists.isVisible(), "RU: top artistlar karuseli ko'rinadi")
check(ctx.settings.get("home_country") == "RU", "Bosh sahifa: davlat saqlanadi")
pick(win.home.cmb_top, 10)
wait(lambda: 0 < len(win.home.panel.model.rows) <= 10, name="top10")
check(len(win.home.panel.model.rows) == 10, "Top 10 almashtirgich")
shot("02_home_ru_top10")

# ---------------- Top 100 va trenddagi qo'shiqlar (1.6.0)
check(sorted(win.home.cmb_top.itemData(i) for i in range(win.home.cmb_top.count())) == [0, 10, 50, 100],
      "Bosh sahifa: Top 10 / 50 / 100 va 'Trenddagi' tanlovi")
check(not win.home.btn_refresh.isVisible(), "Top rejimida trendni yangilash tugmasi yo'q")
pick(win.home.cmb_top, 0)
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
pick(win.home.cmb_top, 100)
wait(lambda: "Top 100" in win.home.h1.text() and win.home.panel.model.rows, name="top100")
check("Top 100" in win.home.h1.text() and len(win.home.panel.model.rows) <= 100, "Top 100 tugmasi ishlaydi")
pick(win.home.cmb_top, 10)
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
check([t.title for t in ap.model.rows] == ["Bojalar", "Ota", "Ona", "Yor-yor"], "Albom to'liq, o'z tartibida")
check(all(any(t is x for x in ap.model.all) for t in ap.model.rows), "Albom: qatorlar umumiy ro'yxatdagilarning o'zi")
_car = win.artist.albums
check(all(c.data["tracks"] for c in _car.cards), "Hech bir albom bo'sh ochilmaydi")
_sb = _car.scroll.horizontalScrollBar()
check(_sb.maximum() > 0 and _car.btn_r.isEnabled() and not _car.btn_l.isEnabled(), "Albomlar qatori: o'ngga surish mumkin")
_car.btn_r.click()
_car.btn_r.click()          # animatsiya tugamasdan ikkinchi bosish
wait(lambda: _car.anim.state() == _car.anim.State.Stopped, 5, "karusel")
check(_sb.value() == min(_sb.maximum(), 2 * int(_car.scroll.viewport().width() * 0.8)), "‹ › tugmalari qatorni suradi")
_car.btn_l.click()
wait(lambda: _car.anim.state() == _car.anim.State.Stopped, 5, "karusel chapga")
_v0 = _sb.value()
_wp = QPointF(_car.scroll.viewport().mapTo(win, _car.scroll.viewport().rect().center()))
for _dy in (-120, 120):
    QTest.wheelEvent(win.windowHandle(), _wp, QPoint(0, _dy))      # oyna orqali: kartadan qatorgacha o'zi ko'tariladi
    pump()
    if _dy < 0:
        check(_sb.value() == min(_sb.maximum(), _v0 + 120) > _v0, "Sichqoncha g'ildiragi albomlar qatorini suradi")
check(_sb.value() == min(_sb.maximum(), _v0 + 120) - 120, "G'ildirak orqaga ham suradi")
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
check(win.settings_page.cmb_theme.currentData() == "light", "Sozlamalardagi mavzu tanlovi ham yangilandi")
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

win.theme.set_mode("dark")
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
_im = next(m for m in lp.panel.model.rows if m.kind == "image")
win.play(_im, list(lp.panel.model.rows))
check(win.toast_w.text() == _t0("play_image") and win.player.current is None, "Havola: rasmda ▶ - tushunarli xabar")
_vd = next(m for m in lp.panel.model.rows if m.kind != "image")
win.play(_vd, list(lp.panel.model.rows))
check(win.player.engine.calls[-1] == ("load", _vd.video_id) and win.player.engine.url == _vd.url
      and len(win.player.queue) == 5 and _im not in win.player.queue, "Havola: video ▶ bilan pleerda (havolasi bilan, rasmsiz)")
win.player.stop()
lp.actions.cb_zip.setChecked(True)
lp.actions._sel()
bl = ctx.manager.batches[-1]
check(bl.name == "Test playlist" or bl.name.startswith("Havolalar"), "Havola: partiya nomi " + bl.name)
wait(lambda: bl.finished, 15, "links batch")
check(bl.counts()["done"] == 6 and bl.zip_path.endswith(".zip"), "Havola: hammasi yuklandi va ZIP qilindi")
win.theme.toggle()
pump(100)
shot("21_links_light")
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

# ---------------- Musiqa pleeri (dvigatel - ui/stream_audio.py, tests/test_stream.py; bu yerda soxtasi)
from app.models import Track as _Tr  # noqa: E402
_mp = win.player
_q = [_Tr("aaaaaaaaaa1", "Birinchi", ["Artist"]), _Tr("aaaaaaaaaa2", "Ikkinchi", ["Artist"])]
_mp.play_track(_q[0], _q)
_eng = _mp.engine
check(isinstance(_eng, FakeEngine) and _eng.calls[-1] == ("load", "aaaaaaaaaa1") and _mp.sub.text() == t("player_loading"),
      "Mini-pleer: qo'shiq dvigatelda ochiladi")
_eng.state.emit({"t": 5.2, "d": 200, "paused": False})
check(_mp._playing and _mp.btn_play.property("icon_name") == "pause" and _mp.time.text() == "0:05 / 3:20"
      and _mp.sub.text() == "Artist" and _mp.pos.maximum() == 200, "Mini-pleer: vaqt, davomiylik va ⏸ holati")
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
check(_eng.calls[-1] == "stop" and not _mp._playing, "Mini-pleer: oxirgisi tugasa dvigatel bo'shatiladi")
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
# ovoz qurilmasi yo'q: xabar turadi, ▶ qayta urinadi
_mp.play_track(_q[0], _q)
_eng.want = False
_eng.state.emit({"nodev": True})
check(_mp.sub.text() == t("player_nodev") and not _mp._playing and not _mp.spin.isVisible(), "Mini-pleer: ovoz qurilmasi yo'q")
_mp.toggle()
check(_eng.calls[-1] == "play" and _mp._playing, "Mini-pleer: qurilma ulangach ▶ davom etadi")
# "Yuklab olish" tugmasi: hozirgi qo'shiq
_nb = len(ctx.manager.batches)
check(_mp.btn_dl.isEnabled() and _mp.btn_dl.accessibleName() == t("player_download"), "Mini-pleer: 'Yuklab olish' tugmasi bor")
_mp.btn_dl.click()
wait(lambda: len(ctx.manager.batches) > _nb and ctx.manager.batches[-1].finished, 10, "player dl")
check([i.track.video_id for i in ctx.manager.batches[-1].items] == ["aaaaaaaaaa1"]
      and win.file_state(_q[0]) == "ok" and _mp._playing, "Mini-pleer: hozirgi qo'shiq yuklandi, musiqa to'xtamadi")

# oldindan tayyorlash, internet kutish, qayta ulanish
_eng.state.emit({"t": 180, "d": 200, "paused": False})
check(("preload", "aaaaaaaaaa2") in _eng.calls, "Mini-pleer: tugashiga 30 s qolganda keyingi qo'shiq tayyorlanadi")
_eng.state.emit({"net": True})
check(_mp.sub.text() == t("player_net"), "Mini-pleer: internet uzilsa 'Internet kutilmoqda'")
_eng.state.emit({"retry": True})
check(_mp.sub.text() == t("player_retry"), "Mini-pleer: qotib qolsa 'Qayta ulanmoqda'")
_eng.state.emit({"t": 181, "d": 200, "paused": False})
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
check(set(_cl.spots) == {"cache", "partial", "update", "temp"} and _cl.spots["partial"].size >= 300_000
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

# ---------------- Xatolar jurnali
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

# ---------------- 2.0.0: YouTube va Brauzer bo'limlari yo'q
check([win.nav_btns[i].text().strip() for i in win.nav_btns] == [_t0(k) for k in (
      "nav_home", "nav_search", "nav_links", "nav_downloads", "nav_settings")] and "nav_youtube" not in _STR
      and "nav_browser" not in _STR, "Yon panel: YouTube va Brauzer bo'limlari yo'q")
check(not [m for m in sys.modules if "WebEngine" in m], "Chromium (Qt WebEngine) yuklanmaydi")
win.search.setText("https://www.youtube.com/watch?v=abcdefghij1")
win.btn_search.click()
wait(lambda: win.links.btn_analyze.isEnabled() and win.links.panel.model.rows, 10, "havola qidiruvdan")
check(win.stack.currentIndex() == LINKS and len(win.links.panel.model.rows) == 1, "Qidiruvga havola qo'yilsa - 'Havoladan yuklash'")

# sarlavha tugmalari: ijro bo'lsa - "Mini-pleer", bo'lmasa "Yig'ish"
_pl = win.player
_pl.play_track(_Track(video_id="own2", title="Yana o'zimniki", artists=["Bojalar"]), [])
pump(50)
_wb = win.win_btns
_rules = []
for _idx in (HOME, SEARCH, LINKS, DOWNLOADS, SETTINGS):
    win.show_page(_idx)
    pump(30)
    _rules.append((_idx, _wb.btn_mini.isVisible(), _wb.btn_min.isVisible()))
check(all(m and not n for _i, m, n in _rules), f"Sarlavha: ijro bor - hamma bo'limda Mini-pleer {_rules}")
_cur_tr, _pl.current = _pl.current, None
win._sync_mini_btn()
pump(30)
check(not _wb.btn_mini.isVisible() and _wb.btn_min.isVisible(), "Sarlavha: pleerda qo'shiq yo'q - Yig'ish")
_pl.current = _cur_tr
win._sync_mini_btn()

# ---------------- Mini-pleer (sarlavhadagi tugma)
win.show_page(HOME)
pump(50)
_bm = win.win_btns.btn_mini
check(_bm.isVisible() and _bm.toolTip() == _t("mini_open"), "Mini-pleer: sarlavhada tugma (ijro bor)")
_pl.engine.state.emit({"t": 3, "d": 200, "paused": False})
_pl.engine.calls.clear()
_bm.click()
pump(200)
_mini = win.mini
# yengil fon rejimi: musiqa o'ynayveradi, pleer bo'shatilmaydi
check(win.bg.active and win.bg.light and _pl.is_playing and "stop" not in _pl.engine.calls,
      "Mini-pleer: yengil fon rejimi (musiqa o'ynayapti)")
_pl.pause()
pump(50)
check(not win.bg.idle.isActive(), "Mini-pleer: pauzada ham pleer bo'shatilmaydi (taymer yo'q)")
win.bg._idle()
check(not win.bg.player_released and "stop" not in _pl.engine.calls, "Mini-pleer: pleer bo'shatilmadi")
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
check(not win.bg.active and not win.bg.light, "Mini-pleer: qaytganda fon rejimidan chiqildi")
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
check(len(_IL.instance().cache) == 0, "Fon: rasm keshi bo'shadi")
check(win.bg.trims >= 1, "Fon: xotira qisqartirildi")
win.player.pause()
pump(50)
check(win.bg.idle.isActive(), "Fon: pauzada oqimni bo'shatish taymeri")
win.bg._idle()
check(win.bg.player_released and eng.calls[-1] == "stop", "Fon: uzoq pauzada xotiradagi oqim bo'shatildi")
eng.calls.clear()
win.player.resume()
check(eng.calls and eng.calls[0][:2] == ("load", "bg1"), "Fon: ▶ bosilsa qo'shiq o'sha joydan qayta ochiladi")
win.player.pause()
win.bring_to_front()
pump(300)
check(win.isVisible() and not win.bg.active, "Fon: tray'dan oyna qaytdi, hammasi tiklandi")
win.show_page(HOME)

# ---------------- Moslashuvchan oyna (UI-2): har o'lchamda hammasi ko'rinadi, sahifa aylanmaydi
import layout_check as _LC  # noqa: E402
from ui import scale as _scl  # noqa: E402
from ui.settings_page import TABS as _STABS  # noqa: E402
_scales, _lens = {}, {}
for _w, _h in ((2560, 1440), (800, 550), (1920, 1080), (1280, 800)):
    win.showNormal()
    win.resize(_w, _h)
    pump(400)
    _scales[_w] = _scl.factor()
    _lens[_w] = win.btn_search.iconSize().width()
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
check(_lens[800] < _lens[1280] < _lens[1920] < _lens[2560], f"Qidiruv lupasi ham kattalashadi {_lens}")
# tor oynada (960 px dan) yon panel o'zi yig'iladi, foydalanuvchi sozlamasi o'zgarmaydi
from ui.main_window import NARROW_W as _NW  # noqa: E402
win.sidebar.set_open(True, animate=False)
win.resize(_NW - 1, 700)
pump(300)
check(not win.sidebar.open and win.side.width() == win.sidebar.rail and ctx.settings.get("sidebar_open"),
      "Tor oyna: yon panel o'zi yig'iladi, sozlama saqlanadi")
win.sidebar.toggle()
pump(400)
check(win.sidebar.open, "Tor oyna: ☰ bilan ochsa bo'ladi")
win.sidebar.toggle()
pump(400)
win.sidebar.set_open(True, animate=False)
win.resize(_NW - 20, 700)
pump(300)
check(win.sidebar.open, "Tor oyna: foydalanuvchi ochgani oyna surilganda yopilib qolmaydi")
win.sidebar.set_open(False, animate=False, save=False)
win.resize(_NW, 700)
pump(300)
check(win.sidebar.open, "Tor oyna: kengayganda yon panel qaytadi")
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

# ---------------- WP4-B: interfeys xatolari
from PySide6.QtCore import QPoint as _QP, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import shiboken6 as _sh  # noqa: E402
from app import media as _LPmedia, report as _rep  # noqa: E402
from app.errors import friendly as _friendly  # noqa: E402
from app.i18n import t  # noqa: E402
from app.models import Track as _Tr  # noqa: E402
_mp = win.player
_q = [_Tr("aaaaaaaaaa1", "Birinchi", ["Artist"]), _Tr("aaaaaaaaaa2", "Ikkinchi", ["Artist"])]
_mp.play_track(_q[0], _q)
_eng, _sl = _mp.engine, _mp.pos
_seeks = lambda: [c for c in _eng.calls if c[0] == "seek"]  # noqa: E731
_eng.state.emit({"t": 10.0, "d": 200.0, "paused": False})
pump(50)
_eng.calls.clear()
_at = lambda f: _QP(int(_sl.width() * f), _sl.height() // 2)  # noqa: E731
QTest.mousePress(_sl, Qt.MouseButton.LeftButton, pos=_at(0.75))
pump(400)
_eng.state.emit({"t": 11.0, "d": 200.0, "paused": False})
check(_sl.isSliderDown() and not _seeks() and abs(_sl.value() - 150) < 8, "Vaqt chizig'i: ushlab turilganda qo'shiq sakramaydi")
QTest.mouseMove(_sl, _at(0.5))
pump(400)
QTest.mouseRelease(_sl, Qt.MouseButton.LeftButton, pos=_at(0.5))
pump(400)
check(len(_seeks()) == 1 and abs(_seeks()[0][1] - 100) < 8, f"Vaqt chizig'i: surishda bitta o'tkazish {_seeks()}")
_eng.state.emit({"t": 10.0, "d": 200.0, "paused": False})
_eng.calls.clear()
for _ in range(3):
    QTest.keyClick(_sl, Qt.Key.Key_Right)
pump(400)
check(len(_seeks()) == 1 and _seeks()[0][1] > 10 and not _mp._seeking, f"Vaqt chizig'i: strelka bilan bitta o'tkazish {_seeks()}")
_eng.calls.clear()
QTest.keyClick(_sl, Qt.Key.Key_Right)
_mp.next()
pump(400)
check(not _seeks() and not _mp._seeking, "Vaqt chizig'i: strelkadan keyin qo'shiq almashsa, yangisi surilmaydi")
_mp.play_track(_q[0], _q)
_eng.failed.emit("x")
_mp.stop()
_eng.calls.clear()
pump(1700)
check(not _eng.calls and not _mp.is_playing, "Pleer: xatodan keyin ⏹ bosilsa keyingisiga o'tmaydi")

win.showMaximized()
pump(50)
win.showMinimized()
pump(50)
win.bring_to_front()
pump(50)
check(win.isMaximized() and not win.isMinimized(), "Yoyilgan oyna tray'dan yoyilganicha qaytadi")

# hammasi yuklangach o'chirish: Enter - bekor qilish; yangi yuklash hisobni to'xtatadi
_pw = []
win.power_runner, win.power_delay = lambda a: _pw.append(a) or True, 2
ctx.settings.set("after_all", "shutdown")
win._maybe_power_action()
_pbx = win._power_box
check(_pbx is not None and _pbx.defaultButton() is not win._power_now and win.isMaximized(),
      "O'chirish hisobi: standart tugma 'Bekor qilish', oyna yoyilganicha")
QTest.keyClick(_pbx, Qt.Key.Key_Return)
pump(50)
check(win._power_box is None and not _pw, "O'chirish hisobi: Enter kompyuterni o'chirmaydi")
ctx.settings.set("after_all", "shutdown")
win._maybe_power_action()
_real_proc = ctx.manager._processor
ctx.manager._processor = lambda *a, **k: (time.sleep(3), _real_proc(*a, **k))[1]
win.download([_Tr("pwr1", "Yangi", ["A"])], "Yangi", False, False, True)
wait(lambda: win._power_box is None, 5, "power cancelled")
check(win._power_box is None and ctx.manager.active() and not _pw, "O'chirish hisobi: yangi yuklash qo'shilsa bekor bo'ladi")
wait(lambda: not ctx.manager.active(), 15, "pwr1")
ctx.manager._processor = _real_proc
win.power_runner = None
win.showNormal()
pump(50)

# havolalar
_lp, _an = win.links, _LPmedia.analyze


def _slow_an(u):
    time.sleep(0.6 if u.endswith("two") else 0.02)
    return _an("https://www.youtube.com/watch?v=" + u[-3:])


_LPmedia.analyze = _slow_an
win.show_page(LINKS)
_rows = lambda: _lp.panel.model.rows  # noqa: E731
_lp.input.setPlainText("https://x.example/two")
_lp.analyze()
_lp._clear()
pump(900)
check(not _rows() and _lp.btn_analyze.isEnabled(), "Havolalar: tahlil paytida 'Tozalash' - natija qaytib tushmaydi")
_lp.input.setPlainText("https://x.example/one https://x.example/two")
_lp.analyze()
wait(lambda: len(_rows()) == 1, 5, "link one")
_lp.panel.model.toggle(0)
wait(lambda: len(_rows()) == 2, 5, "link two")
check([x.checked for x in _rows()] == [False, True], "Havolalar: olib tashlangan belgi keyingi natijada qaytmaydi")
_LPmedia.analyze = _an
ctx.settings.set("hide_versions_default", True)
from ui.links_page import LinksPage as _LPg  # noqa: E402
_lp2 = _LPg(win)
_lp2.panel.set_tracks([_LPmedia.media_from_info({"id": "q", "title": "Song (Remix)", "channel": "K", "ie_key": "Youtube", "url": "u"})])
check(_lp2.panel.info.text() == "1 ta fayl", "Havolalar: 'ta qo'shiq' emas, 'ta fayl'")
check(len(_lp2.panel.model.rows) == 1, "Havolalar: remiks yashirin filtr sababli yo'qolib qolmaydi")
_offers = []
_lp2.ctx = _NS(offer_login=_offers.append)
for _site in ("Instagram", "youtube"):
    _lp2._errors, _lp2._results = [], {}
    _lp2._one_failed(_lp2._req, "https://x.example/" + _site, RuntimeError(f"ERROR: [{_site}] a: login required"))
    check(("YouTube" in _lp2._errors[0]) == (_site == "youtube") == bool(_offers), f"Kirish taklifi faqat YouTube uchun ({_site})")
ctx.settings.set("hide_versions_default", False)
_lp2.deleteLater()

# "Standart holatlar" ochiq sahifalarga ham darhol o'tadi (filtrsiz "Havoladan yuklash" dan tashqari)
from ui.widgets import CheckBox as _CB  # noqa: E402
for _key, _get in (("make_zip", lambda pg: pg.actions.cb_zip), ("numbering", lambda pg: pg.actions.cb_num),
                   ("hide_versions", lambda pg: pg.panel.cb_hide)):
    _cb = next(c for c in win.settings_page.findChildren(_CB) if c.accessibleName() == t(_key))
    _was = _cb.isChecked()
    for _on in (not _was, _was):
        _cb.setChecked(_on)
        check(all(_get(pg).isChecked() == _on for pg in (win.home, win.search_page, win.artist)), f"Standart holat darhol: {t(_key)}")
        check(not _lp.panel.cb_hide.isChecked(), "Standart holat: havolalarda yashirin filtr yoqilmaydi")

# qidiruv va davlat xatosi: eski natijalar yangi nom ostida qolmaydi
_sp = win.search_page
win.search.setText("aaa")
win._do_search()
wait(lambda: _sp.panel.model.rows, 5, "search aaa")
FakeYTMusic.fail = RuntimeError("timed out")
win.search.setText("bbb")
win._do_search()
check(not _sp.panel.model.rows and "bbb" in _sp.h1.text(), "Qidiruv: yangi so'rovda eski natijalar darhol tozalanadi")
wait(lambda: _sp.btn_retry.isVisible(), 5, "search error")
check(_sp.btn_retry.isVisible() and not _sp.panel.model.rows, "Qidiruv: xatoda xabar va qayta urinish")
win.show_page(HOME)
_cc = "KZ" if win.home.country != "KZ" else "RU"
pick(win.home.cmb_country, _cc)
wait(lambda: win.home.btn_retry.isVisible(), 5, "home error")
check(win.home.btn_retry.isVisible() and not win.home.artists.isVisible(), "Bosh sahifa: xatoda boshqa davlat artistlari qolmaydi")
FakeYTMusic.fail = None
win.home.btn_retry.click()
wait(lambda: win.home.panel.model.rows, 5, "home retry")

# yangilanishlar
import app.updater as _upd  # noqa: E402


def _bad_upd(progress=None):
    raise RuntimeError("timed out")


_old_upd, _upd.update = _upd.update, _bad_upd
win.update_bar.show_offer("e")
win.update_bar.btn_update.click()
_msg = t("upd_fail", e=_friendly(RuntimeError("timed out")))
wait(lambda: win.update_bar.text.text() == _msg, 5, "ytdlp fail")
check(win.update_bar.btn_update.isEnabled() and win.update_bar.text.text() == _msg,
      "yt-dlp yangilanmadi: panelda xato va tugma yana ishlaydi")
_upd.update = _old_upd
from ui.app_update import APPLY_FAILED as _AF, AVAILABLE as _AV, IDLE as _ID, LATEST as _LT, READY as _RD, AppUpdate as _AU  # noqa: E402
_au, _sg = _AU(ctx.settings, supported=True), win.settings_page
ctx.settings.set("app_update_last_check", 0.0)
_due = {}
for _st in (_ID, _LT, _RD, _AV):
    _au.state = _st
    _due[_st] = _au.due()
check(_due == {_ID: True, _LT: True, _RD: False, _AV: False}, f"Yangilanish: 24 soatdan keyin yana tekshiriladi {_due}")
ctx.settings.set("app_update_last_check", time.time())
check(not _au.due(), "Yangilanish: hozirgina tekshirilgan bo'lsa qayta so'ralmaydi")
_old_au, _sg.app_update, _restarts = _sg.app_update, _au, []
_au.state = _AF
_au.changed.connect(_sg._app_changed)
_au.changed.emit()
ctx.restart = lambda: _restarts.append(1)
check(_sg.btn_app.text() == t("app_retry_btn") and _sg.btn_app.isEnabled(), "Sozlamalar: qo'llanmagan yangilanish - 'Qayta urinish'")
_sg.btn_app.click()
check(_restarts == [1], "Sozlamalar: 'Qayta urinish' dasturni qayta ochadi")
win._force_close = False
del ctx.restart
_au.changed.disconnect(_sg._app_changed)
_sg.app_update = _old_au
_sg._app_changed()

# oynalar xotirada qolmaydi, hisobot yuborilayotganda Esc
for _open in (win.open_about, win.open_report):
    _d = _open()
    pump(30)
    QTimer.singleShot(0, _d.reject)          # foydalanuvchi yopgandek (hodisalar siklidan)
    pump(100)
    check(not _sh.isValid(_d), f"{type(_d).__name__}: yopilgach o'chadi")
_real_send, _real_can = _rep.send, _rep.can_send_now
_rep.send, _rep.can_send_now = (lambda *a, **k: (time.sleep(0.6), "sent")[1]), lambda: 0
_d = win.open_report()
_d.text.setPlainText("xato")
_d.btn_send.click()
pump(50)
_d.reject()
pump(100)
check(_sh.isValid(_d), "Hisobot: yuborilayotganda Esc - oyna hali o'chmaydi")
wait(lambda: not _sh.isValid(_d), 5, "report sent")
check(not _sh.isValid(_d) and win.toast_w.text() == t("report_sent"), "Hisobot: yuborilgach xabar chiqadi, oyna o'chadi")
_rep.send, _rep.can_send_now = _real_send, _real_can

# rasm qayta so'raladi; yo'q papka
_ilo = ImageLoader.instance()
_ilo.hook, _ilo.RETRY_S = (lambda u: None), 0.2
_first = _ilo.get("zz")
_ilo.hook = fake_pix
_second = _ilo.get("zz")
time.sleep(0.25)
check(_first is None and _second is None and _ilo.get("zz") is not None, "Muqova: ochilmagani birozdan keyin qayta so'raladi")
del _ilo.RETRY_S
_dir = ctx.settings.get("download_dir")
with open(os.path.join(TMP, "fayl"), "w") as _f:
    _f.write("x")
ctx.settings.set("download_dir", os.path.join(TMP, "fayl", "ichida"))
win.downloads.btn_folder.click()
check(win.toast_w.isVisible() and win.toast_w.text() != t("report_sent"), "Papkani ochish: papka yaratib bo'lmasa xabar chiqadi")
ctx.settings.set("download_dir", _dir)


class _FakeLogin:
    n = 0

    def cancel(self):
        self.n += 1


ctx.yt_login = _FakeLogin()

import ui.main_window as _mwm  # noqa: E402
_mwm.ask = lambda *a: True   # yuklashlar bo'lsa so'raladi - sinovda "Ha"
win.quit_app()
pump(50)
check(getattr(win, "_closing", False) and not win.isVisible() and not win.bg.active,
      "Dasturdan chiqish: oyna to'liq yopildi (fonga emas)")
check(ctx.yt_login.n == 1, "Dasturdan chiqish: YouTube'ga kirish kutilayotgan bo'lsa bekor qilinadi")
print(f"\n{len(CHECKS) - len(FAILS)}/{len(CHECKS)} tekshiruv o'tdi. Skrinshotlar: {SHOTS}")
sys.exit(1 if FAILS else 0)
