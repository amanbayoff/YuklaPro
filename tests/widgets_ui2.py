"""Vidjet testlari (pastdagi pleer, yon panel, ElideLabel): alohida jarayonda (tests/test_ui2.py ishga tushiradi),
chunki boshqa test fayllari QCoreApplication yaratadi."""
import os
import sys
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _wait(app, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


def _pump(app, sec):
    from PySide6.QtCore import QCoreApplication, QEvent
    end = time.time() + sec
    while time.time() < end:
        app.processEvents()
        # deleteLater: hodisalar tsiklisiz (processEvents) o'z-o'zidan bajarilmaydi
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        time.sleep(0.01)


# ---------------------------------------------------------------- pastdagi pleer (dvigatel soxta)
def _player(tmp_path):
    from PySide6.QtCore import QObject, Signal
    from app.config import Settings
    from ui.player import MiniPlayer

    class Engine(QObject):
        state = Signal(dict)
        ended = Signal()
        failed = Signal(str)

        def __init__(self, parent=None):
            super().__init__(parent)
            self.vid, self.want, self.calls = "", False, []

        def load(self, vid, url=None, start=0):
            self.vid, self.want = vid, True
            self.calls.append((vid, url, start))

        def preload(self, vid, url=None):
            self.calls.append(("pre", vid, url))

        def set_volume(self, v):
            pass

        def stop(self):
            self.vid, self.want = "", False

    class Player(MiniPlayer):
        engine_factory = Engine
    return Player(Settings(str(tmp_path / "s.json")))


def _songs(n):
    from app.models import Track
    return [Track(video_id=f"s{i}", title=f"Nom {i}", artists=["A"]) for i in range(n)]


def test_player_download_button(qapp, tmp_path):
    p = _player(tmp_path)
    got = []
    p.download_requested.connect(lambda: got.append(p.current.video_id))
    assert not p.btn_dl.isEnabled()                     # qo'shiq yo'q
    p.play_track(_songs(1)[0], [])
    assert p.btn_dl.isEnabled() and p.btn_dl.toolTip() and p.btn_dl.accessibleName()
    p.btn_dl.click()
    assert got == ["s0"]


def test_player_failure_goes_to_next_and_stops_after_limit(qapp, tmp_path):
    from app.i18n import t
    p = _player(tmp_path)
    q = _songs(20)
    p.play_track(q[0], q)
    for i in range(p.MAX_SKIPS - 1):
        p.engine.failed.emit("xato")
        assert not p.is_playing and t("player_skip_next") in p.sub.full_text()      # avval xabar
        assert _wait(qapp, lambda: p.current.video_id == f"s{i + 1}", 4) and p.is_playing
    p.engine.failed.emit("xato")
    _pump(qapp, 1.8)
    assert p.current.video_id == f"s{p.MAX_SKIPS - 1}" and not p.is_playing         # cheksiz aylanmaydi
    assert t("player_skip_next") not in p.sub.full_text()
    p.next()                                            # yana xato bersa hisob boshidan
    p.engine.failed.emit("xato")
    assert _wait(qapp, lambda: p.is_playing, 4)
    p.engine.state.emit({"t": 2.0, "d": 100.0, "paused": False})
    assert p._failed_n == 0                             # ovoz chiqdi


def test_player_failure_skip_cancelled_by_user(qapp, tmp_path):
    p = _player(tmp_path)
    q = _songs(5)
    p.play_track(q[0], q)
    p.engine.failed.emit("xato")
    p.play_track(q[3])                                  # foydalanuvchi o'zi boshqasini tanladi
    _pump(qapp, 1.8)
    assert p.current.video_id == "s3"


def test_player_failure_keeps_position(qapp, tmp_path):
    p = _player(tmp_path)
    p.play_track(_songs(1)[0], [])
    p.engine.state.emit({"t": 42.0, "d": 100.0, "paused": False})
    p.engine.vid = ""                                   # StreamAudio xatoda to'xtaydi
    p.engine.failed.emit("xato")
    p.toggle()
    assert p.engine.calls[-1] == ("s0", None, 42)


def test_player_duplicate_songs_and_images_in_queue(qapp, tmp_path):
    from app.media import Media
    p = _player(tmp_path)
    a, b, c = _songs(3)
    img = Media(video_id="x:1", title="Rasm", url="http://a/1.jpg", kind="image")
    vid = Media(video_id="tiktok:1", title="Klip", url="https://tiktok.com/1")
    p.play_track(a, [a, b, a, img, vid, c])
    assert [x.video_id for x in p.queue] == ["s0", "s1", "tiktok:1", "s2"]
    p.next()
    p.engine.state.emit({"t": 80.0, "d": 100.0, "paused": False})
    p.engine.state.emit({"t": 81.0, "d": 100.0, "paused": False})
    assert p.engine.calls.count(("pre", "tiktok:1", vid.url)) == 1      # keyingisi bir marta, havolasi bilan tayyorlanadi
    p.engine.ended.emit()
    assert p.engine.calls[-1] == ("tiktok:1", vid.url, 0)
    p.save_state()
    p2 = _player(tmp_path)
    assert p2.restore_state() and p2.current.url == vid.url and len(p2.queue) == 4


# ---------------------------------------------------------------- yon panel: tor ustun (faqat belgilar)
class _S(dict):
    def get(self, k, d=None):
        return super().get(k, d)

    def set(self, k, v):
        self[k] = v


def test_sidebar_rail(qapp):
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from ui.sidebar import Sidebar
    root = QWidget()
    root.resize(800, 500)
    lay = QHBoxLayout(root)
    side = QWidget()
    lay.addWidget(side)
    lay.addWidget(QWidget(), 1)
    st = _S(sidebar_open=False)          # oldingi ochilishda yig'ilgan edi - tor ustun bilan ochiladi
    sb = Sidebar(side, root, st, 232, rail=72)
    modes = []
    sb.changed.connect(modes.append)
    root.show()
    qapp.processEvents()
    assert side.isVisible() and side.width() == 72 and not sb.edge.isVisible()
    sb.toggle()
    assert _wait(qapp, lambda: side.width() == 232, 3) and st["sidebar_open"] is True and modes == [True]
    sb.toggle()
    assert _wait(qapp, lambda: side.width() == 72, 3) and st["sidebar_open"] is False
    _pump(qapp, 0.3)
    assert side.isVisible() and side.width() == 72      # animatsiya tugagach ham yashirilmaydi
    sb.set_widths(300, 90)                              # masshtab o'zgardi
    assert side.width() == 90 and sb.current_width() == 90
    assert sb.wheel(200, 0, now=1.0) and sb.open
    root.close()


# ---------------------------------------------------------------- ElideLabel: havola (Sozlamalar -> Tozalash yo'llari)
def test_elide_label_link_keeps_html_valid(qapp):
    from ui.widgets import ElideLabel
    lb = ElideLabel("", "Small")
    lb.setToolTip("ochish")
    long_path = "C:\\Users\\" + "juda_uzun_papka\\" * 20 + "<fayl>&.txt"
    lb.set_link("file:///C:/x%20y", long_path, "#abcdef")
    lb.resize(200, 20)
    lb._elide()
    from PySide6.QtWidgets import QLabel
    shown = QLabel.text(lb)
    assert shown.startswith('<a href="file:///C:/x%20y" style="color: #abcdef;">') and shown.endswith("</a>")
    assert "&lt;" in shown or "…" in shown             # matn HTML sifatida ekranlangan, qisqargan
    assert lb.text() == long_path and lb.is_elided()
    assert long_path in lb.toolTip() and "ochish" in lb.toolTip()     # to'liq yo'l + doimiy maslahat
    lb.resize(5000, 20)
    lb._elide()
    assert not lb.is_elided() and lb.toolTip() == "ochish"
    lb.setText("oddiy")                                 # oddiy matnga qaytish - HTML qolmaydi
    assert QLabel.text(lb) == "oddiy"


# ---------------------------------------------------------------- 2.0.0: yangi dizayn
class _Theme:
    def __init__(self, qapp, mode="dark"):
        from ui.theme import ThemeManager
        self.settings = _S(theme=mode)
        self.tm = ThemeManager(qapp, self.settings)


def test_dialogs_enter_and_escape(qapp, monkeypatch):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog
    from ui.about_dialog import AboutDialog
    from ui.report_dialog import ReportDialog
    from ui.whats_new import WhatsNewDialog
    from ui.widgets import ask
    _Theme(qapp)

    def key(k):
        QTimer.singleShot(100, lambda: QTest.keyClick(QApplication.activeModalWidget(), k))
    for k, want in ((Qt.Key.Key_Return, True), (Qt.Key.Key_Escape, False)):
        key(k)
        assert ask(None, "Sarlavha", "Savol?") is want
    for make in (AboutDialog, lambda: WhatsNewDialog([])):
        for k in (Qt.Key.Key_Return, Qt.Key.Key_Escape):
            d = make()
            d.show()
            assert _wait(qapp, d.isVisible)
            QTest.keyClick(d.focusWidget() or d, k)
            assert not d.isVisible(), (type(d).__name__, k)
    calls = []
    monkeypatch.setattr(ReportDialog, "submit", lambda self, log: calls.append(("submit", log)))
    monkeypatch.setattr(ReportDialog, "choose_images", lambda self: calls.append("images"))
    d = ReportDialog()
    d.show()
    QTest.keyClick(d.name, Qt.Key.Key_Return)           # maydonda Enter - yuborish, rasm tanlash oynasi emas
    assert calls == [("submit", False)]
    QTest.keyClick(d.name, Qt.Key.Key_Escape)
    assert not d.isVisible() and d.result() == QDialog.DialogCode.Rejected


def test_batch_card_cancel_text_and_theme_colors(qapp, tmp_path):
    from app.i18n import t
    from app.models import ST_CANCEL, ST_DONE, ST_ERR
    from app.downloader import Batch
    from ui.downloads_page import BatchCard
    from ui.theme import DARK, LIGHT
    th = _Theme(qapp)
    b = Batch(id="b", name="B", items=[_item(x) for x in _songs(3)], zip=False, numbering=False, force=False,
              out_dir=str(tmp_path), kbps=320, translit=False, max_len=100, parallel=1)
    for it, st, msg in zip(b.items, (ST_CANCEL, ST_ERR, ST_DONE), (t("st_cancelled"), "Sabab", "")):
        it.status, it.message = st, msg
    card = BatchCard(b, None)
    rows = [card.items[i.track.video_id] for i in b.items]
    assert rows[0].text(2) == t("st_cancel")            # "bekor qilindi — bekor qilindi" emas
    assert rows[1].text(2) == t("st_error") + " — Sabab"
    assert rows[2].foreground(2).color().name() == DARK["ok"]
    th.tm.set_mode("light")
    _page_theme(card)
    assert rows[2].foreground(2).color().name() == LIGHT["ok"] and rows[1].foreground(2).color().name() == LIGHT["err"]


def _item(track):
    from app.downloader import Item
    return Item(track=track)


def _page_theme(card):
    """DownloadsPage.refresh_theme bitta karta bilan (sahifaning o'zi butun ilovani talab qiladi)."""
    from types import SimpleNamespace
    from ui.downloads_page import DownloadsPage
    DownloadsPage.refresh_theme(SimpleNamespace(cards={"b": card}, refresh_history=lambda: None))


def test_link_color_follows_theme(qapp):
    from PySide6.QtWidgets import QLabel
    from ui.theme import DARK, LIGHT
    from ui.widgets import ElideLabel
    th = _Theme(qapp)
    lb = ElideLabel("")
    lb.set_link("file:///x", "yo'l", "text2")
    lb.show()
    assert DARK["text2"] in QLabel.text(lb)
    th.tm.set_mode("light")
    qapp.processEvents()
    assert LIGHT["text2"] in QLabel.text(lb)


def test_qss_images_survive_cleanup(qapp, tmp_path, monkeypatch):
    """QSS belgilari (strelka, ✓) kesh papkasida: "Tozalash" ularni o'chirsa, ochiq oynada belgilar yo'qolardi."""
    import tempfile
    from app import cleanup
    from ui.theme import DARK, LIGHT, _indicator_images
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "l"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "a"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    files = [f for c in (DARK, LIGHT) for f in _indicator_images(c).values()]
    junk = os.path.join(os.path.dirname(files[0]), "img", "x.bin")
    os.makedirs(os.path.dirname(junk), exist_ok=True)
    with open(junk, "wb") as f:
        f.write(b"1" * 10)
    for spot in cleanup.scan(set()):
        cleanup.clean(spot)
    assert len(files) == 6 and all(os.path.isfile(f) for f in files) and not os.path.exists(junk)


def test_long_checkbox_wraps_and_toggles_on_text(qapp):
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from ui.widgets import CheckBox
    _Theme(qapp)
    cb = CheckBox("Juda uzun sozlama nomi " * 6)
    cb.setFixedWidth(200)
    cb.show()
    qapp.processEvents()
    assert cb.heightForWidth(200) > 3 * cb.fontMetrics().height() and cb.accessibleName()
    QTest.mouseClick(cb, Qt.MouseButton.LeftButton, pos=QPoint(150, cb.height() - 4))
    assert cb.isChecked()
