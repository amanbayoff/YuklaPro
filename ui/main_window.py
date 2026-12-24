"""Asosiy oyna: yon navigatsiya, yuqori qidiruv, sahifalar, mini-pleer."""
from __future__ import annotations

import os

from PySide6.QtCore import QEvent, QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QLineEdit, QMainWindow, QMessageBox,
                               QVBoxLayout, QWidget)

from app import media
from app.i18n import t
from app.paths import asset
from app.media import Media

from . import icons, scale
from .scale import px
from .downloads_page import DownloadsPage
from .sidebar import Sidebar
from .links_page import LinksPage
from .pages import ArtistPage, HomePage, SearchPage
from .player import MiniPlayer
from .settings_page import SettingsPage
from .async_util import run_async
from .browser import BrowserSection
from .web import BrowserPage
from .theme import C
from .titlebar import DragArea, ResizeGrips, WindowButtons, frameless_flags, round_corners
from .update_bar import UpdateBar
from .widgets import CurrentStack, GradientBackground, Toast, ask, button, label, refresh_icons

HOME, SEARCH, ARTIST, DOWNLOADS, SETTINGS, YOUTUBE, LINKS, BROWSER = range(8)
WEB_PAGES = (YOUTUBE, BROWSER)
SIDE_W, RAIL_W = 232, 72      # yon panel: to'liq / yig'ilgan (faqat belgilar)
WM_POWERBROADCAST, PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC = 0x0218, 0x0007, 0x0012


class MainWindow(QMainWindow):
    def __init__(self, app_ctx):
        super().__init__()
        self.app_ctx = app_ctx
        self.settings = app_ctx.settings
        self.history = app_ctx.history
        self.manager = app_ctx.manager
        self.ytm = app_ctx.ytm
        self.theme = app_ctx.theme
        self.ytdlp_source = app_ctx.ytdlp_source
        self._back: list[tuple] = []
        self._playing = ""
        self._checking = self._check_again = False
        self.setObjectName("MainWin")
        # Windows tizim ramkasi o'rniga o'z sarlavhamiz (tugmalar yuqori o'ngda, bo'sh joydan sudraladi)
        self.setWindowFlags(frameless_flags())
        self.setWindowTitle("YuklaPro")
        self.setWindowIcon(QIcon(asset("icon.png")))
        self.resize(1320, 860)
        self.setMinimumSize(scale.MIN_W, scale.MIN_H)   # moslashuvchan: kichik oynada hammasi kichrayadi

        root = GradientBackground()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        # ---- yon panel
        side = QWidget()
        side.setObjectName("Sidebar")
        side.setFixedWidth(SIDE_W)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 18)
        self.side_lay = sl
        sl.setSpacing(4)
        logo_w = DragArea()
        logo_row = QHBoxLayout(logo_w)
        logo_row.setContentsMargins(10, 0, 0, 18)
        self.logo_row = logo_row
        self.logo_icon = label()
        logo = QPixmap(asset("icon_small.png")).scaled(
            60, 60, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        logo.setDevicePixelRatio(2.0)  # 30x30 logik o'lcham, yuqori DPI ekranda ham tiniq
        self.logo_icon.setPixmap(logo)
        logo_row.addWidget(self.logo_icon)
        self.logo_text = label("YuklaPro", "Logo")
        logo_row.addWidget(self.logo_text)
        logo_row.addStretch(1)
        sl.addWidget(logo_w)
        self.nav = QButtonGroup(self)
        self.nav_btns = {}
        for idx, key, ic in ((HOME, "nav_home", "home"), (SEARCH, "nav_search", "search"),
                             (YOUTUBE, "nav_youtube", "youtube"), (BROWSER, "nav_browser", "globe"),
                             (LINKS, "nav_links", "link"),
                             (DOWNLOADS, "nav_downloads", "download"), (SETTINGS, "nav_settings", "settings")):
            b = button("  " + t(key), "Nav", ic)
            b.setIconSize(QSize(22, 22))
            b.setCheckable(True)
            b.setToolTip(t(key))          # tor ustunda (faqat belgilar) bo'lim nomi shu yerda
            b.setProperty("nav_text", "  " + t(key))
            self.nav.addButton(b, idx)
            self.nav_btns[idx] = b
            sl.addWidget(b)
        sl.addStretch(1)
        self.side_info = label("", "Small", wrap=True)
        sl.addWidget(self.side_info)

        # ---- yuqori panel
        top = DragArea()
        top.setObjectName("TopBar")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(20, 14, 8, 6)
        self.top_lay = tl
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(t("search_ph"))
        self.search.setMaximumWidth(560)
        self.search.setMinimumWidth(320)
        self.search.setClearButtonEnabled(True)
        self.search_action = self.search.addAction(icons.icon("search", C["text2"], 20),
                                                   QLineEdit.ActionPosition.LeadingPosition)
        self.btn_theme = button("", "Icon", tooltip=t("theme_toggle"))
        self.btn_theme.setIconSize(QSize(22, 22))
        self.btn_report = button("  " + t("report_btn"), "Link", "report", t("report_title"))
        self.btn_quit = button("", "Icon", "power", t("quit_app_tip"))
        self.btn_quit.setAccessibleName(t("quit_app"))
        self.btn_quit.setIconSize(QSize(20, 20))
        self.btn_menu = button("", "Icon", "menu", t("sidebar_toggle"))
        self.btn_menu.setIconSize(QSize(22, 22))
        tl.addWidget(self.btn_menu)
        tl.addSpacing(6)
        tl.addWidget(self.search, 1)
        tl.addStretch(1)
        tl.addWidget(self.btn_report)
        tl.addWidget(self.btn_theme)
        tl.addWidget(self.btn_quit)
        self.win_btns = WindowButtons(self)
        wb = QVBoxLayout()
        wb.setContentsMargins(8, 0, 0, 0)
        wb.addWidget(self.win_btns)
        wb.addStretch(1)
        topw = QWidget()
        tw = QHBoxLayout(topw)
        tw.setContentsMargins(0, 0, 0, 0)
        tw.setSpacing(0)
        tw.addWidget(top, 1)
        tw.addLayout(wb)

        # ---- sahifalar
        self.stack = CurrentStack()
        self.home = HomePage(self)
        self.search_page = SearchPage(self)
        self.artist = ArtistPage(self)
        self.downloads = DownloadsPage(self)
        self.settings_page = SettingsPage(self)
        self.youtube = BrowserPage(self)     # ichki brauzer (youtube.com)
        self.links = LinksPage(self)
        self.browser = BrowserSection(self)  # "Brauzer": oddiy brauzer yorliqlar bilan (profil YouTube bilan umumiy)
        for w in (self.home, self.search_page, self.artist, self.downloads, self.settings_page,
                  self.youtube, self.links, self.browser):
            self.stack.addWidget(w)
        self.panels = [self.home.panel, self.search_page.panel, self.artist.panel, self.links.panel]

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        self.topw = topw
        content.addWidget(topw)
        self.update_bar = UpdateBar()
        ub = QHBoxLayout()
        ub.setContentsMargins(36, 4, 24, 4)
        self.ub_lay = ub
        ub.addWidget(self.update_bar)
        content.addLayout(ub)
        content.addWidget(self.stack, 1)
        mid = QHBoxLayout()
        mid.setContentsMargins(0, 0, 0, 0)
        mid.setSpacing(0)
        mid.addWidget(side)
        mid.addLayout(content, 1)

        self.side = side
        self.player = MiniPlayer(self.settings)
        rl = QVBoxLayout(root)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addLayout(mid, 1)
        rl.addWidget(self.player)
        self.sidebar = Sidebar(side, root, self.settings, SIDE_W, self, rail=RAIL_W)
        self.sidebar.changed.connect(self._sidebar_mode)
        self._sidebar_mode(self.sidebar.open)
        self.btn_menu.clicked.connect(self.sidebar.toggle)
        self.toast_w = Toast(root)
        self.grips = ResizeGrips(self)
        self._sync_frame()
        # moslashuvchan oyna: o'lcham o'zgarishi tugagach (debounce) masshtab qayta hisoblanadi
        self._scale_timer = QTimer(self)
        self._scale_timer.setSingleShot(True)
        self._scale_timer.setInterval(120)
        self._scale_timer.timeout.connect(self._rescale)

        # ---- ulanishlar
        self.nav.idClicked.connect(self.show_page)
        self.search.returnPressed.connect(self._do_search)
        self.search_action.triggered.connect(self._do_search)
        self.btn_theme.clicked.connect(self.theme.toggle)
        self.btn_report.clicked.connect(self.open_report)
        self.btn_quit.clicked.connect(self.quit_app)
        self.theme.changed.connect(self._theme_changed)
        self.player.playing_changed.connect(self._playing_changed)
        # Bir vaqtda bitta ovoz manbai: YouTube, "Brauzer" va pastki pleer - qaysi biri boshlansa, qolganlari
        # pauza (pauza qilingan manba o'zi davom etmaydi).
        for web_page in (self.youtube, self.browser):
            web_page.video_playing.connect(lambda on, w=web_page: on and self._source_started(w))
            web_page.media_started.connect(lambda w=web_page: self._source_started(w))
            web_page.login_requested.connect(self._web_login)
        self.player.user_play.connect(self._music_user_play)
        self.player.state_changed.connect(self._update_tray)
        # oddiy fayl yuklashlari (pdf, zip, rasm...) ichki brauzerdan - "Yuklashlar" sahifasiga
        from . import web as _web
        _web.set_download_handler(self._web_download)
        # Sarlavha tugmalari: YouTube/Brauzer bo'limida - "Yig'ish", boshqalarida (ijro bo'lsa) - "Mini-pleer"
        self.mini = None
        self.win_btns.btn_mini.clicked.connect(self.open_mini)
        self.player.state_changed.connect(self._sync_mini_btn)
        self.mediakeys = None
        self._tray_menu = None
        self.apply_web_settings()
        yt_login = getattr(app_ctx, "yt_login", None)
        if yt_login is not None:
            yt_login.changed.connect(self._sync_web_login)
        self._sync_web_login()
        self.player.restore_state()
        self.player.login_hint = lambda: yt_login is not None and yt_login.info() is None
        self.manager.item_changed.connect(self._item_changed)
        self.manager.batch_changed.connect(self._update_dl_badge)
        self.manager.batch_finished.connect(self._batch_finished)
        self.manager.history_changed.connect(self.refresh_lists)
        self.manager.ytdlp_outdated.connect(self._on_outdated)
        self.manager.throttled.connect(lambda _bid, n: self.toast(t("throttled_toast", n=n), error=True))
        self.update_bar.update_clicked.connect(lambda: self.settings_page.update_ytdlp(silent=False))
        self.update_bar.restart_clicked.connect(self.restart_app)
        self.update_bar.cookies_clicked.connect(self.open_cookie_settings)
        self.manager.login_needed.connect(self.offer_login)
        if getattr(app_ctx, "ytdlp_pending", ""):
            self.update_bar.show_restart(app_ctx.ytdlp_pending)
        yt = getattr(app_ctx, "yt_login", None)
        if yt is not None:
            yt.connected.connect(self._yt_connected)
        au = getattr(app_ctx, "app_update", None)
        if au is not None:
            self.update_bar.app_update_clicked.connect(au.download)
            au.changed.connect(self._on_app_update)
            self._on_app_update()

        from .background import BackgroundMode
        self.bg = BackgroundMode(self)
        # birinchi o'rnatish: "Nima yangi" ko'rsatilmaydi (1.6.2 dan eski versiyadan yangilanganda - ko'rsatiladi)
        if not self.settings.get("last_seen_version") and not self.settings.get("first_run_done"):
            from app.paths import APP_VERSION
            self.settings.set("last_seen_version", APP_VERSION)
        self._news_checked = False
        # yon paneldagi logotip bosilsa - "Dastur haqida"
        for w in (self.logo_icon, self.logo_text):
            w.setCursor(Qt.CursorShape.PointingHandCursor)
            w.setToolTip(t("about_title"))
            w.installEventFilter(self)

        self._theme_changed()
        self._rescale(force=True)
        self.show_page(HOME)
        QTimer.singleShot(0, self.home.load)
        self.check_files()

    # ------------------------------------------------------------ ctx API (sahifalar uchun)
    def state(self, video_id):
        return self.manager.track_state(video_id)

    def file_state(self, tr):
        return self.history.file_state(tr)

    def check_files(self):
        """Yuklangan fayllar joyidami: fonda tekshiriladi (sekin USB/tarmoq diski oynani qotirmasin)."""
        if self._checking:
            self._check_again = True
            return
        self._checking, self._check_again = True, False
        run_async(self.history.scan, on_done=self._files_checked)

    def _files_checked(self, changed: bool):
        self._checking = False
        if changed:
            self.refresh_lists()
            self.downloads.refresh_history()
        if self._check_again:
            self.check_files()

    def web_pages(self):
        return (self.youtube, self.browser)

    def pause_web(self):
        for w in self.web_pages():
            w.pause()

    def watching_id(self):
        from .web import video_id
        return video_id(self.youtube.url()) if self.stack.currentIndex() == YOUTUBE else ""

    def open_video(self, m, queue=None):
        """Video endi ichki brauzerda (YouTube'ning o'z sahifasida) ochiladi. Musiqa video ovoz bilan boshlanganda
        pauza bo'ladi (bir vaqtda bitta ovoz manbai; o'zi qayta yoqilmaydi)."""
        self._back.clear()
        self._set_page(YOUTUBE)
        self.youtube.open(m.url)

    def open_links(self, url: str):
        """Brauzerdan "Boshqa formatlar va pleylist": havoladan yuklash sahifasida tahlil."""
        self.links.input.setPlainText(url)
        self.show_page(LINKS)
        self.links.analyze()

    def set_immersive(self, on: bool):
        """Video butun ekranga: yon panel, qidiruv va pleer yashiriladi."""
        ws = (self.side, self.topw, self.update_bar, self.player)
        if on:
            self._imm_vis = [w.isVisible() for w in ws]
            for w in ws:
                w.hide()
            self.sidebar.suspend(True)
        else:
            self.sidebar.suspend(False)
            for w, vis in zip(ws, getattr(self, "_imm_vis", [True] * len(ws))):
                w.setVisible(vis)

    def playing_id(self):
        return self._playing

    def play(self, tr, queue=None):
        if isinstance(tr, Media):
            if tr.kind == "image":
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                QDesktopServices.openUrl(QUrl(tr.image_url or tr.url))
                return
            self.open_video(tr, queue)
            return
        self.pause_web()
        self.player.play_track(tr, queue)

    # ------------------------------------------------------------ musiqa <-> YouTube bo'limi
    def _source_started(self, src):
        """Ichki brauzer bo'limida (YouTube yoki "Brauzer") ovoz boshlandi: boshqa manbalar pauza."""
        if getattr(self, "_closing", False):
            return
        for w in self.web_pages():
            if w is not src and w.view is not None:
                w.pause()
        self.player.pause()
        self._update_tray()

    def _music_user_play(self):
        """Foydalanuvchi pastki pleerda ▶ bosdi: ichki brauzerdagi video/audio to'xtatiladi."""
        for w in self.web_pages():
            if w.playing or w.view is not None:
                w.pause()

    def apply_web_settings(self):
        from . import web
        s = self.settings
        web.configure(s.get("adblock"), s.get("sponsorblock"), s.get("sb_categories"))

    def _sync_web_login(self):
        """"YouTube'ga kirish" hisobi ichki brauzerga ham (chiqilsa - u yerdan ham chiqiladi)."""
        from app.browser_login import cookies_path
        from . import web
        yt = getattr(self.app_ctx, "yt_login", None)
        path = cookies_path() if (yt is not None and yt.info() is not None) else ""
        if web.set_login_file(path):
            # keyingi aylanishda: bu chaqiruv brauzer navigatsiyasi ichidan kelishi mumkin (kirish so'rovi ->
            # Sozlamalar -> holat o'zgardi) - navigatsiya ichida yangi navigatsiya Chromium'ni yiqitadi
            QTimer.singleShot(0, self, self._reload_web)

    def _exit_web_fullscreen(self):
        """Ichki brauzerdagi video butun ekranda bo'lsa - chiqiladi (sahifa o'zi panelni qaytaradi)."""
        for w in self.web_pages():
            if w.fullscreen and w.view is not None:
                from PySide6.QtWebEngineCore import QWebEnginePage
                w.view.page().triggerAction(QWebEnginePage.WebAction.ExitFullScreen)

    def _reload_web(self):
        for w in self.web_pages():
            w.reload()

    def _web_login(self):
        """Ichki brauzerda Google kirish sahifasi (yoki kirish oynasi) ochilmoqchi bo'ldi ("Obuna bo'lish", "Kirish"
        va h.k.): Google u yerda kirishga ruxsat bermaydi - o'rniga Sozlamalardagi "YouTube'ga kirish" bo'limi.
        Signal web.Page dan navigatsiya tugagach (QTimer 0) keladi."""
        if getattr(self, "_closing", False):
            return
        self._exit_web_fullscreen()
        if self.bg.active or not self.isVisible():
            self.bring_to_front()
        self.toast(t("web_login_hint"))
        self.open_cookie_settings()

    # ------------------------------------------------------------ media tugmalar va tray
    def _media_key(self, name: str):
        {"toggle": self.player.toggle, "next": self.player.next, "prev": self.player.prev}[name]()

    def _update_tray(self, force: bool = False):
        p = self.player
        if getattr(self, "_closing", False) or (not p.has_media() and not force and not self.bg.active):
            return
        from PySide6.QtWidgets import QMenu
        if self._tray_menu is None:
            m = QMenu(self)
            self._tray_title = m.addAction("")
            self._tray_title.setEnabled(False)
            m.addSeparator()
            self._tray_toggle = m.addAction("", p.toggle)
            self._tray_next = m.addAction(t("tray_next"), p.next)
            self._tray_prev = m.addAction(t("tray_prev"), p.prev)
            m.addSeparator()
            m.addAction(t("tray_open"), self.bring_to_front)
            m.addAction(t("report_btn"), self.open_report)
            m.addSeparator()
            m.addAction(t("quit_app"), self.quit_app)
            self._tray_menu = m
        title = " — ".join(x for x in p.display() if x)
        self._tray_title.setText(title[:60] or "YuklaPro")
        self._tray_toggle.setText(t("tray_pause") if p.is_playing else t("tray_play"))
        self._tray_toggle.setEnabled(p.has_media())
        self._tray_next.setEnabled(p.btn_next.isEnabled())
        self._tray_prev.setEnabled(p.has_media())
        n = self.notifier()
        n.set_menu(self._tray_menu, ("YuklaPro — " + title[:80]) if title else "YuklaPro")

    def download(self, tracks, name, zip_, numbering, force):
        if not tracks:
            self.toast(t("nothing_selected"), error=True)
            return
        if len(tracks) == 1 and not force and self.history.is_downloaded(tracks[0]):
            if not ask(self, "YuklaPro", t("redownload_q")):
                return
            force = True
        # papka nomi: bitta artistning qo'shiqlari bo'lsa - artist nomi
        artists = {tr.main_artist for tr in tracks if tr.main_artist}
        if not isinstance(tracks[0], Media) and len(artists) == 1 and (
                len(tracks) == 1 or self.stack.currentIndex() != HOME):
            name = artists.pop()
        b = self.manager.enqueue(tracks, name, zip_, numbering, force)
        if b is None:
            return
        todo = sum(1 for it in b.items if it.status == "wait")
        if todo == 0:
            self.toast(t("all_already"))
        else:
            self.toast(t("queued", n=todo))
        self.refresh_lists()
        self._update_dl_badge()

    def open_artist(self, browse_id, name=""):
        if not browse_id:
            return
        self._push_back()
        self.artist.open(browse_id, name)
        self._set_page(ARTIST)

    def go_back(self):
        if self._back:
            idx, _ = self._back.pop()
            self._set_page(idx)
        else:
            self._set_page(HOME)

    def toast(self, msg, error=False):
        self.toast_w.show_msg(msg, error=error)

    def refresh_lists(self, *_):
        for p in self.panels:
            p.model.refresh_all()

    def change_language(self):
        self.app_ctx.rebuild_window()

    # ------------------------------------------------------------ ichki
    def _push_back(self):
        cur = self.stack.currentIndex()
        if cur != ARTIST:
            self._back.append((cur, None))

    def show_page(self, idx):
        if idx != ARTIST:
            self._back.clear()
        self._set_page(idx)

    def _set_page(self, idx):
        prev = self.stack.currentIndex()
        if prev in WEB_PAGES and idx != prev:
            # boshqa bo'limga o'tilsa video fonda o'ynab qolmasin (PiP oynasi o'ynayveradi)
            (self.youtube if prev == YOUTUBE else self.browser).pause(pip=False)
        self.stack.setCurrentIndex(idx)
        page = self.stack.currentWidget()
        if getattr(page, "_scaled_at", None) != scale.factor():
            page._scaled_at = scale.factor()     # yashirin paytda masshtab o'zgargan: joylashuv qayta hisoblansin
            scale.invalidate(page)
        self.stack.updateGeometry()
        if idx == ARTIST:
            nav_idx = self._back[-1][0] if self._back else SEARCH
        else:
            nav_idx = idx
        b = self.nav_btns.get(nav_idx)
        if b:
            b.setChecked(True)
        self._sync_mini_btn()
        ph = {YOUTUBE: "yt_search_ph", BROWSER: "browser_search_ph"}.get(idx, "search_ph")
        self.search.setPlaceholderText(t(ph))
        if idx == YOUTUBE:
            self.youtube.ensure_loaded()
        elif idx == BROWSER:
            self.browser.ensure_loaded()

    def _do_search(self):
        q = self.search.text().strip()
        if not q:
            return
        cur = self.stack.currentIndex()
        if cur == YOUTUBE:      # YouTube bo'limida: qidiruv/havola ichki brauzerda ochiladi
            self.youtube.search(q)
            return
        if cur == BROWSER:      # "Brauzer": havola ochiladi, matn - tanlangan qidiruv tizimida
            self.browser.search(q)
            return
        if media.find_urls(q):  # havola qo'yildi -> havoladan yuklash
            self.links.input.setPlainText(q)
            self.show_page(LINKS)
            self.links.analyze()
            return
        self._back.clear()
        self._set_page(SEARCH)
        self.search_page.search(q)

    def _theme_changed(self):
        refresh_icons(self)
        self.btn_theme.setIcon(icons.icon("sun" if self.theme.is_dark() else "moon", C["text"], 22))
        self.search_action.setIcon(icons.icon("search", C["text2"], 20))
        self.player.refresh_theme()
        self.win_btns.refresh()
        if self.mini is not None:
            self.mini.refresh_theme()
        for p in self.panels:
            p.view.viewport().update()
        self.downloads.refresh_history()
        self.centralWidget().update()

    def _playing_changed(self, vid):
        self._playing = vid
        if vid:
            self.pause_web()       # o'z pleerimizda qo'shiq boshlandi
        for p in self.panels:
            p.view.viewport().update()

    def _item_changed(self, _bid, vid):
        base = vid.split("|")[0]
        for p in self.panels:
            p.model.refresh_video(vid)
            if base != vid:
                p.model.refresh_video(base)

    def _update_dl_badge(self, *_):
        running = [b for b in self.manager.batches if not b.finished]
        txt = "  " + t("nav_downloads")
        if running:
            left = sum(1 for b in running for it in b.items if it.status in ("wait", "run", "net"))
            txt += f"  ({left})"
        b = self.nav_btns[DOWNLOADS]
        b.setProperty("nav_text", txt)
        b.setToolTip(txt.strip())
        if self.sidebar.open:
            b.setText(txt)

    def _sidebar_mode(self, open_: bool):
        """Yon panel: ochiq - belgi + nom; yig'ilgan - tor ustunda faqat belgilar (nom maslahatda)."""
        for b in self.nav_btns.values():
            b.setText(b.property("nav_text") if open_ else "")
            if b.property("rail") != (not open_):
                b.setProperty("rail", not open_)
                b.style().unpolish(b)
                b.style().polish(b)
        self.logo_text.setVisible(open_)
        self.side_info.setVisible(open_)

    def _batch_finished(self, bid):
        b = self.manager.get(bid)
        self._update_dl_badge()
        if not b or getattr(self.app_ctx, "window", self) is not self:  # qayta qurilgan eski oyna emas
            return
        self.check_files()
        self._maybe_power_action()
        if not b.complete:  # to'xtatilganlari bor: partiya hali tugamagan, xabar chiqmaydi
            self.refresh_lists()
            return
        c = b.counts()
        self.refresh_lists()
        if c["done"] == 0 and c["error"] == 0:  # hammasi o'tkazilgan/bekor qilingan
            return
        # oyna orqada (yoki kichraytirilgan) bo'lsa - Windows bildirishnomasi, oldinda bo'lsa - ichki xabar
        if self.settings.get("notify") and not self._is_foreground():
            body = (t("notify_body_err", name=b.name, done=c["done"], err=c["error"]) if c["error"]
                    else t("notify_body", name=b.name, done=c["done"]))
            if self.notifier().notify("YuklaPro", body):
                return
        self.toast(t("finished_toast", name=b.name, done=c["done"], err=c["error"]), error=c["error"] > 0)

    # ------------------------------------------------------------ hammasi yuklangach: uxlatish / o'chirish
    power_delay = 60      # ogohlantirish soniyalari (testlarda kamaytiriladi)
    power_runner = None   # testlar uchun: haqiqiy buyruq o'rniga chaqiriladi

    def _maybe_power_action(self):
        from app import power
        action = self.settings.get("after_all")
        if action not in ("sleep", "shutdown") or getattr(self, "_power_box", None) is not None:
            return
        if not power.queue_idle(self.manager.batches):
            return
        # bir marta bajariladi: keyingi navbat kompyuterni yana o'chirib qo'ymasin
        self.settings.set("after_all", "none")
        self.settings_page.set_after_all("none")
        self._power_action = action
        self._power_left = int(self.power_delay)
        box = QMessageBox(self)
        box.setWindowTitle(t("power_title"))
        box.setIcon(QMessageBox.Icon.Warning)
        self._power_now = box.addButton(t("power_now"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(t("cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setModal(False)
        box.finished.connect(self._power_closed)
        self._power_box = box
        self._power_timer = QTimer(self)
        self._power_timer.timeout.connect(self._power_tick)
        self._power_text()
        box.show()
        self.showNormal()
        self.raise_()
        self._power_timer.start(1000)

    def _power_text(self):
        key = "power_sleep_in" if self._power_action == "sleep" else "power_shutdown_in"
        self._power_box.setText(t(key, n=self._power_left))

    def _power_tick(self):
        self._power_left -= 1
        if self._power_left <= 0:
            self._power_fire()
        else:
            self._power_text()

    def _power_closed(self, _r=None):
        box = getattr(self, "_power_box", None)
        if box is None:
            return
        fire = box.clickedButton() is self._power_now
        self._power_timer.stop()
        self._power_box = None
        if fire:
            self._power_fire()

    def _power_fire(self):
        from app import power
        self._power_timer.stop()
        box, self._power_box = getattr(self, "_power_box", None), None
        if box is not None:
            box.blockSignals(True)
            box.close()
            box.deleteLater()
        if not power.run(self._power_action, runner=self.power_runner):
            self.toast(t("power_fail"), error=True)

    def _is_foreground(self) -> bool:
        return self.isVisible() and not self.isMinimized() and self.isActiveWindow()

    def notifier(self):
        """Bildirishnoma xizmati ilova bo'yicha bitta (oyna qayta qurilsa ham)."""
        n = getattr(self.app_ctx, "notifier", None)
        if n is None:
            from .notifier import Notifier
            n = Notifier()
            self.app_ctx.notifier = n
        if not getattr(n, "_wired", False):
            n.clicked.connect(lambda: self.app_ctx.window.bring_to_front(DOWNLOADS)
                              if getattr(self.app_ctx, "window", None) is not None else self.bring_to_front(DOWNLOADS))
            n.opened.connect(lambda: self.app_ctx.window.bring_to_front()
                             if getattr(self.app_ctx, "window", None) is not None else self.bring_to_front())
            n._wired = True
        return n

    def bring_to_front(self, page=None):
        self.bg.leave()
        if getattr(self, "mini", None) is not None and self.mini.isVisible():
            self.mini.hide()          # to'liq oyna qaytdi - mini-pleer kerak emas
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()
        if page is not None:
            self.show_page(page)

    # ------------------------------------------------------------ o'z ramkamiz
    def _sync_frame(self):
        """Yoyilganda chet chizig'i va tutqichlar yo'q; oddiy holatda 1 px chegara (ramkasiz oyna fonda yo'qolmasin)."""
        m = 0 if (self.isMaximized() or self.isFullScreen()) else 1
        self.setContentsMargins(m, m, m, m)
        self.win_btns.sync()
        self.grips.update()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grips.update()
        self._fit_top()
        if hasattr(self, "_scale_timer"):
            self._scale_timer.start()

    # ------------------------------------------------------------ moslashuvchan oyna (ui/scale.py)
    def _rescale(self, force: bool = False):
        f = scale.compute(self.width(), self.height())
        changed = self.theme.set_scale(f) if hasattr(self.theme, "set_scale") else scale.set_factor(f)
        if changed or force:
            self.apply_scale()

    def apply_scale(self):
        """Masshtab o'zgardi: o'lchamlari kodda berilgan joylar (kengliklar, belgilar, muqovalar) yangilanadi.
        Shriftlar va QSS o'lchamlari ThemeManager.set_scale da."""
        self.sidebar.set_widths(px(SIDE_W), px(RAIL_W))
        self.side_lay.setContentsMargins(px(14), px(18), px(14), px(18))
        self.side_lay.setSpacing(px(4))
        self.logo_row.setContentsMargins(px(10), 0, 0, px(18))
        n = px(30)
        logo = QPixmap(asset("icon_small.png")).scaled(
            n * 2, n * 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        logo.setDevicePixelRatio(2.0)
        self.logo_icon.setPixmap(logo)
        self.top_lay.setContentsMargins(px(20), px(14), px(8), px(6))
        self.ub_lay.setContentsMargins(px(36), px(4), px(24), px(4))
        self.search.setMaximumWidth(px(560))
        self.search.setMinimumWidth(px(140))
        self.win_btns.apply_scale()
        self.player.apply_scale()
        for i in range(self.stack.count()):
            w = self.stack.widget(i)
            if hasattr(w, "apply_scale"):
                w.apply_scale()
        scale.apply_icons(self.centralWidget())
        scale.invalidate(self.centralWidget())
        cur = self.stack.currentWidget()
        if cur is not None:
            cur._scaled_at = scale.factor()
        self._fit_top()

    def _fit_top(self):
        """Tor oynada "Muammo haqida xabar" faqat belgi bo'lib qoladi (yuqori panel kesilmasin)."""
        if not hasattr(self, "btn_report"):
            return
        wide = self.width() - self.side.width() >= px(900)
        txt = "  " + t("report_btn") if wide else ""
        if self.btn_report.text() != txt:
            self.btn_report.setText(txt)

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.WindowStateChange:
            self._sync_frame()
        elif e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.check_files()       # foydalanuvchi fayllarni Explorer'da o'chirgan bo'lishi mumkin

    def showEvent(self, e):
        if getattr(self, "bg", None) is not None:
            self.bg.leave()     # oyna qayta ko'rindi (tray, ikkinchi nusxa...): fon rejimidan chiqish
        super().showEvent(e)
        if not getattr(self, "_rounded", False):
            self._rounded = True
            round_corners(self)
        if not getattr(self, "_news_checked", True):
            self._news_checked = True
            QTimer.singleShot(700, self._maybe_whats_new)
        if self.mediakeys is None:
            from .mediakeys import MediaKeys
            self.mediakeys = MediaKeys(self)
            self.mediakeys.pressed.connect(self._media_key)

    # ------------------------------------------------------------ uyqu rejimi
    def eventFilter(self, obj, e):
        if obj in (getattr(self, "logo_icon", None), getattr(self, "logo_text", None)) \
                and e.type() == QEvent.Type.MouseButtonPress and e.button() == Qt.MouseButton.LeftButton:
            self.open_about()      # bosilganda oyna sudralmaydi - "Dastur haqida"
            return True
        return super().eventFilter(obj, e)

    def nativeEvent(self, event_type, message):
        """Windows: kompyuter uyqudan uyg'onganda "Internet kutilmoqda" elementlari darhol tekshiriladi."""
        if os.name == "nt" and event_type in (b"windows_generic_MSG", "windows_generic_MSG"):
            try:
                import ctypes.wintypes
                msg = ctypes.wintypes.MSG.from_address(int(message))
                if msg.message == WM_POWERBROADCAST and msg.wParam in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
                    self.manager.wake()
            except (ValueError, TypeError, OSError):
                pass
        return super().nativeEvent(event_type, message)

    # ------------------------------------------------------------ yt-dlp yangilanishi
    def _on_outdated(self, err: str):
        """Yuklash YouTube o'zgargani sababli xato berdi: yangilashni taklif qilish (sessiyada bir marta)."""
        if not self.isVisible():  # qayta qurilib, yopilgan eski oyna
            return
        if getattr(self.app_ctx, "ytdlp_pending", ""):
            self.update_bar.show_restart(self.app_ctx.ytdlp_pending)
        elif not getattr(self.app_ctx, "ytdlp_offered", False):
            self.app_ctx.ytdlp_offered = True
            self.update_bar.show_offer(err)

    def _on_app_update(self):
        if getattr(self.app_ctx, "window", self) is self or self.isVisible():
            self.update_bar.show_app(self.app_ctx.app_update)

    def offer_login(self, name: str = ""):
        """Kukilar faqat kerak bo'lganda so'raladi: yuklash "akkaunt kerak" xatosini berganda, sessiyada bir marta.
        Kukilar allaqachon ulangan bo'lsa taklif ko'rsatilmaydi (xato matnining o'zi yetarli)."""
        yt = getattr(self.app_ctx, "yt_login", None)
        if not self.isVisible():
            return
        # kukilar qo'lda ulangan bo'lsa - taklif yo'q; "YouTube'ga kirish" orqali bo'lsa - eskirgan, qayta kirish
        if self.settings.get("cookies_browser") and not (yt is not None and yt.is_ours()):
            return
        if getattr(self.app_ctx, "login_offered", False):
            return
        self.app_ctx.login_offered = True
        self.update_bar.show_login(t("login_offer", name=name or "video"))

    def _yt_connected(self):
        if getattr(self.app_ctx, "window", self) is self:
            self.toast(t("yt_ok"))
            self.activateWindow()

    def open_browser_settings(self):
        """"Brauzer" panelidagi ⚙: Sozlamalar -> "Brauzer" bo'limi."""
        self.show_page(SETTINGS)
        self.settings_page.show_tab("web")

    def clear_browser_cookies(self) -> bool:
        """Sozlamalar -> "Brauzer": kukilarni tozalash (profil umumiy - YouTube hisobidan ham chiqiladi)."""
        if not ask(self, t("browser_clear_cookies"), t("browser_clear_cookies_q")):
            return False
        from . import web
        web.clear_cookies()
        yt = getattr(self.app_ctx, "yt_login", None)
        if yt is not None and yt.info() is not None:
            yt.logout()                 # dastur holati ham "chiqilgan" (yuklashlar kukisiz)
        QTimer.singleShot(0, self, self._reload_web)
        self.toast(t("browser_cleared"))
        return True

    def _web_download(self, req):
        """Ichki brauzerda oddiy fayl yuklandi (pdf, zip, rasm...): yuklash papkasiga, "Yuklashlar" ro'yxatiga."""
        from app.downloader import unique_path
        d = self.manager.out_dir()
        os.makedirs(d, exist_ok=True)
        name = os.path.basename(req.downloadFileName() or req.suggestedFileName() or "") or "download"
        path = unique_path(os.path.join(d, name))
        req.setDownloadDirectory(os.path.dirname(path))
        req.setDownloadFileName(os.path.basename(path))
        req.accept()
        self.downloads.add_web_download(req)
        self.toast(t("web_file_started", name=os.path.basename(path)))
        self._update_dl_badge()

    def open_cookie_settings(self):
        self.update_bar.hide()
        self.show_page(SETTINGS)
        self.settings_page.focus_cookies()

    def ytdlp_updated(self, ver: str):
        """Yangi yt-dlp yuklandi: u faqat qayta ishga tushganda ulanadi."""
        self.app_ctx.ytdlp_pending = ver
        self.update_bar.show_restart(ver)

    def restart_app(self):
        # tasdiq so'ralmaydi: hech narsa yo'qolmaydi - navbat saqlanadi, chala yuklashlar yangi jarayonda davom etadi
        restart = getattr(self.app_ctx, "restart", None)
        if restart:
            self._force_close = True
            restart()  # navbatni saqlaydi, chalalarni to'xtatadi (bekor qilmaydi), keyin qayta ochadi

    # ------------------------------------------------------------ fonda ishlash, chiqish, hisobot
    def can_background(self) -> bool:
        from .notifier import Notifier
        return bool(self.settings.get("run_in_background")) and Notifier.available()

    def go_background(self):
        """Oyna yashiriladi, dastur trayda ishlaydi (musiqa va yuklashlar davom etadi), xotira tejaladi."""
        self.hide()
        self.bg.enter()
        self._update_tray(force=True)
        if not self.settings.get("bg_hint_shown"):
            self.settings.set("bg_hint_shown", True)
            self.notifier().notify("YuklaPro", t("bg_running"))

    # ------------------------------------------------------------ mini-pleer (ui/mini_player.py)
    def _sync_mini_btn(self):
        """YouTube va "Brauzer" bo'limida - oddiy "Yig'ish"; boshqa bo'limlarda uning o'rnida "Mini-pleer"
        (pleerda qo'shiq bo'lmasa mini-pleer bo'sh bo'lardi - unda ham "Yig'ish")."""
        if not hasattr(self, "win_btns") or not hasattr(self, "player"):
            return
        mini = self.player.has_media() and self.stack.currentIndex() not in WEB_PAGES
        for b, on in ((self.win_btns.btn_mini, mini), (self.win_btns.btn_min, not mini)):
            if b.isVisibleTo(self.win_btns) != on:
                b.setVisible(on)

    def open_mini(self):
        """Asosiy oyna yashiriladi va yengil fon rejimi (ichki brauzer sahifalari uxlaydi, keshlar bo'shaydi,
        ustuvorlik pasayadi - musiqa o'ynayveradi va pleer bo'shatilmaydi), o'ng pastda mini-pleer."""
        if not self.player.has_media():
            return None
        from .mini_player import MiniPlayer
        if self.mini is None:
            self.mini = MiniPlayer(self.player)
            self.mini.restore_requested.connect(self.close_mini)
            self.mini.quit_requested.connect(self.quit_app)
        self._exit_web_fullscreen()
        if self.isFullScreen():
            self.showNormal()
        scr = self.screen()
        self.mini.apply_scale()
        self.mini.sync()
        self.mini.place(scr)
        self.hide()
        self.bg.enter(light=True)       # oyna yashirilgandan keyin: Qt faqat ko'rinmas sahifani uxlata oladi
        self.mini.show()
        self.mini.raise_()
        return self.mini

    def close_mini(self):
        if self.mini is not None:
            self.mini.hide()
        self.bring_to_front()

    def quit_app(self):
        """"Dasturdan chiqish": hammasi yopiladi, fonda hech narsa qolmaydi."""
        if self.manager.active() and not ask(self, "YuklaPro", t("quit_q")):
            return
        self._force_close = True
        self.close()
        n = getattr(self.app_ctx, "notifier", None)
        if n is not None:
            n.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def open_about(self):
        from .about_dialog import AboutDialog
        if self.bg.active or not self.isVisible():
            self.bring_to_front()
        dlg = AboutDialog(self)
        dlg.open()
        self._about_dlg = dlg
        return dlg

    def open_whats_new(self, force: bool = False):
        """Yangilanishdan keyingi birinchi ochilishda (force - Sozlamalardagi "Nima yangi" tugmasi)."""
        from app.paths import APP_VERSION
        from app.changelog import ver_tuple
        from .whats_new import WhatsNewDialog, entries_to_show
        last = self.settings.get("last_seen_version") or ""
        if not force and last and ver_tuple(last) >= ver_tuple(APP_VERSION):
            return None
        entries = entries_to_show("" if force else last)
        self.settings.set("last_seen_version", APP_VERSION)
        if not entries and not force:
            return None
        dlg = WhatsNewDialog(entries, self)
        dlg.open()
        self._news_dlg = dlg
        return dlg

    def _maybe_whats_new(self):
        if self.isVisible() and not self.bg.active and not getattr(self, "_closing", False):
            self.open_whats_new()

    def open_report(self):
        from .report_dialog import ReportDialog
        if self.bg.active or not self.isVisible():
            self.bring_to_front()
        dlg = ReportDialog(self, self.settings, self.toast)
        dlg.open()
        self._report_dlg = dlg
        return dlg

    def closeEvent(self, e):
        if not getattr(self, "_force_close", False) and self.can_background():
            e.ignore()
            self.go_background()
            return
        if self.manager.active() and not getattr(self, "_force_close", False):
            if not ask(self, "YuklaPro", t("quit_q")):
                e.ignore()
                return
        # yuklashlar bekor qilinmaydi: dastur chiqayotganda (aboutToQuit) navbat saqlanib to'xtatiladi
        self._closing = True
        if getattr(self, "mini", None) is not None:
            self.mini.hide()          # close() emas: closeEvent asosiy oynani qaytarib ochadi
            self.mini.deleteLater()
            self.mini = None
        self.player.save_state()
        self.player.stop()
        for w in self.web_pages():
            w.shutdown()
        if self.mediakeys is not None:
            self.mediakeys.unregister()
        self.bg.leave()
        super().closeEvent(e)
        if not getattr(self, "_replaced", False):
            n = getattr(self.app_ctx, "notifier", None)
            if n is not None:
                n.hide()
            from PySide6.QtWidgets import QApplication
            QTimer.singleShot(0, QApplication.quit)   # setQuitOnLastWindowClosed(False): o'zimiz chiqamiz
