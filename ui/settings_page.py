"""Sozlamalar sahifasi."""
from __future__ import annotations

import os

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit,
                               QScrollArea, QSpinBox, QVBoxLayout, QWidget)

from app.errors import friendly
from app.i18n import t
from app.paths import APP_NAME, APP_VERSION, find_tool
from app import updater

from .async_util import run_async
from .pages import ScrollPage
from .scale import px
from .track_list import ActionBar, TrackPanel
from .widgets import CheckBox, CurrentStack, ElideLabel, button, hsep, label, set_state

# Sozlamalar bo'limlari: chapda ro'yxat, o'ngda tanlangan bo'lim (sig'masa o'z ichida aylanadi)
TABS = ("general", "download", "account", "update", "clean")


class SettingRows(QVBoxLayout):
    """Sozlama qatorlari: chapda nom, o'ngda boshqaruv, orasida ingichka chiziq."""

    def addRow(self, text: str, field):
        if self.count():
            self.addWidget(hsep())
        row = QHBoxLayout()
        row.setSpacing(16)
        name = label(text, "RowName", wrap=True)  # balandligi (QSS) boshqaruvniki bilan teng: birinchi qatorda turadi
        row.addWidget(name, 1, Qt.AlignmentFlag.AlignTop)
        if isinstance(field, QWidget):
            name.setBuddy(field)
            field.setAccessibleName(text)
            row.addWidget(field, 2)
        else:
            row.addLayout(field, 2)
        self.addLayout(row)


class SettingsPage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, with_actions=False, parent=parent)
        s = ctx.settings
        self.lay.addWidget(label(t("nav_settings"), "H1"))
        self.tab_grp = QButtonGroup(self)
        self.tab_btns: dict[str, object] = {}
        self.nav = QWidget()
        trow = QVBoxLayout(self.nav)
        trow.setContentsMargins(0, 0, 0, 0)
        trow.setSpacing(4)
        for i, key in enumerate(TABS):
            b = button(t("st_tab_" + key), "SetTab")
            b.setCheckable(True)
            self.tab_grp.addButton(b, i)
            self.tab_btns[key] = b
            trow.addWidget(b)
        trow.addStretch(1)
        self.tabs = CurrentStack()
        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(2, 4, 2, 4)
        cl.addWidget(self.tabs)
        split = QHBoxLayout()
        self.split = split
        split.addWidget(self.nav)
        split.addWidget(card, 1)
        self.lay.addLayout(split, 1)
        self.tab_lays: dict[str, QVBoxLayout] = {}
        for key in TABS:
            w = QWidget()
            w.setObjectName("ScrollBody")
            v = QVBoxLayout(w)
            v.addWidget(label(t("st_tab_" + key), "H2"))
            self.tab_lays[key] = v
            sc = QScrollArea()
            sc.setObjectName("SettingsTab_" + key)
            sc.setWidgetResizable(True)
            sc.setFrameShape(QFrame.Shape.NoFrame)
            sc.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            sc.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            sc.setWidget(w)
            self.tabs.addWidget(sc)
        self.tab_grp.idClicked.connect(self.show_tab)

        form, gform, aform = SettingRows(), SettingRows(), SettingRows()      # "Yuklash", "Umumiy", "Hisob"
        self.forms = (form, gform, aform)

        self.ed_dir = QLineEdit(ctx.manager.out_dir())
        self.ed_dir.setReadOnly(True)
        self.ed_dir.setMinimumWidth(80)
        btn_dir = button(t("s_choose"), None, "folder")
        btn_dir.clicked.connect(self._choose_dir)
        row = QHBoxLayout()
        row.addWidget(self.ed_dir, 1)
        row.addWidget(btn_dir)
        form.addRow(t("s_folder"), row)

        self.cmb_lang = QComboBox()
        self.cmb_lang.addItem("O'zbekcha (lotin)", "uz")
        self.cmb_lang.addItem("Русский", "ru")
        self.cmb_lang.setCurrentIndex(0 if s.get("language") == "uz" else 1)
        self.cmb_lang.currentIndexChanged.connect(self._lang)
        gform.addRow(t("s_language"), self.cmb_lang)

        self.cmb_theme = QComboBox()
        for key in ("system", "dark", "light"):
            self.cmb_theme.addItem(t("theme_" + key), key)
        self.cmb_theme.setCurrentIndex(["system", "dark", "light"].index(s.get("theme")))
        self.cmb_theme.currentIndexChanged.connect(
            lambda i: ctx.theme.set_mode(self.cmb_theme.itemData(i)))
        ctx.theme.changed.connect(self._sync_theme)      # yuqoridagi ☀/☾ tugmasi bilan almashtirilganda
        gform.addRow(t("s_theme"), self.cmb_theme)

        self.cmb_q = QComboBox()
        for q in (320, 256, 192, 128):
            self.cmb_q.addItem(f"{q} kbps", q)
        self.cmb_q.setCurrentIndex([320, 256, 192, 128].index(int(s.get("quality"))))
        self.cmb_q.currentIndexChanged.connect(lambda i: s.set("quality", self.cmb_q.itemData(i)))
        form.addRow(t("s_quality"), self.cmb_q)

        self.sp_par = QSpinBox()
        self.sp_par.setRange(1, 8)
        self.sp_par.setValue(int(s.get("parallel")))
        self.sp_par.valueChanged.connect(self._parallel)
        form.addRow(t("s_parallel"), self.sp_par)

        from app.config import RATE_LIMITS
        self.cmb_rate = QComboBox()
        for kb in RATE_LIMITS:
            text = (t("rate_none") if not kb else t("rate_mb", n=f"{kb / 1024:g}") if kb >= 1024
                    else t("rate_kb", n=kb))
            self.cmb_rate.addItem(text, kb)
        self.cmb_rate.setCurrentIndex(max(0, self.cmb_rate.findData(int(s.get("rate_limit_kbs")))))
        self.cmb_rate.setToolTip(t("rate_hint"))
        self.cmb_rate.currentIndexChanged.connect(self._rate)
        form.addRow(t("s_rate"), self.cmb_rate)

        self.cmb_exists = QComboBox()
        for key in ("auto", "skip", "overwrite", "rename"):
            self.cmb_exists.addItem(t("exists_" + key), key)
        self.cmb_exists.setCurrentIndex(max(0, self.cmb_exists.findData(s.get("on_exists"))))
        self.cmb_exists.currentIndexChanged.connect(self._on_exists)
        form.addRow(t("s_on_exists"), self.cmb_exists)

        self.cmb_after = QComboBox()
        for key in ("none", "sleep", "shutdown"):
            self.cmb_after.addItem(t("after_" + key), key)
        self.cmb_after.setCurrentIndex(max(0, self.cmb_after.findData(s.get("after_all"))))
        self.cmb_after.setToolTip(t("after_hint"))
        self.cmb_after.currentIndexChanged.connect(
            lambda i: s.set("after_all", self.cmb_after.itemData(i)))
        abox = QVBoxLayout()
        abox.setSpacing(6)
        abox.addWidget(self.cmb_after)
        abox.addWidget(label(t("after_hint"), "Small", wrap=True))
        gform.addRow(t("s_after_all"), abox)

        self.sp_len = QSpinBox()
        self.sp_len.setRange(40, 200)
        self.sp_len.setValue(int(s.get("max_name_len")))
        self.sp_len.valueChanged.connect(lambda v: s.set("max_name_len", int(v)))
        form.addRow(t("s_maxlen"), self.sp_len)

        # "YouTube'ga kirish": foydalanuvchining o'z brauzeri orqali (cookies.txt qo'lda kerak emas)
        self.yt = getattr(ctx.app_ctx, "yt_login", None)
        self.cmb_browser = QComboBox()
        for b in (self.yt.browsers() if self.yt else []):
            self.cmb_browser.addItem(b["name"], b["id"])
        self.btn_yt = button(t("login_btn"), "Primary")
        self.btn_yt.clicked.connect(self._yt_clicked)
        self.btn_yt_logout = button(t("yt_logout"))
        self.btn_yt_logout.clicked.connect(self._yt_logout)
        yrow = QHBoxLayout()
        yrow.addWidget(self.cmb_browser, 1)
        yrow.addWidget(self.btn_yt)
        yrow.addWidget(self.btn_yt_logout)
        ybox = QVBoxLayout()
        ybox.setSpacing(6)
        ybox.addLayout(yrow)
        self.lbl_yt = label("", "Small", wrap=True)
        ybox.addWidget(self.lbl_yt)
        aform.addRow(t("s_yt_account"), ybox)
        if self.yt is not None:
            self.yt.changed.connect(self._yt_changed)
        self._yt_changed()

        self.cmb_cookies = QComboBox()
        for val, text in (("", t("cookies_none")), ("file", t("cookies_file_opt")), ("firefox", "Firefox"),
                          ("edge", "Microsoft Edge"), ("chrome", "Google Chrome"), ("opera", "Opera"),
                          ("brave", "Brave")):
            self.cmb_cookies.addItem(text, val)
        self.cmb_cookies.setCurrentIndex(max(0, self.cmb_cookies.findData(s.get("cookies_browser"))))
        self.cmb_cookies.currentIndexChanged.connect(self._cookies)
        self.btn_cookie_file = button(t("cookies_choose"), None, "folder")
        self.btn_cookie_file.clicked.connect(self._choose_cookie_file)
        self.btn_cookie_check = button(t("cookies_check"))
        self.btn_cookie_check.clicked.connect(self.check_cookies)
        crow = QHBoxLayout()
        crow.addWidget(self.cmb_cookies, 1)
        crow.addWidget(self.btn_cookie_file)
        crow.addWidget(self.btn_cookie_check)
        cbox = QVBoxLayout()
        cbox.setSpacing(6)
        cbox.addLayout(crow)
        self.lbl_cookies = label("", "Small", wrap=True)   # tanlov izohi va tekshiruv natijasi
        cbox.addWidget(self.lbl_cookies)
        aform.addRow(t("s_cookies"), cbox)
        self._cookie_hint()

        self._build_log(gform)

        defaults = QVBoxLayout()
        defaults.setSpacing(8)
        defaults.setContentsMargins(0, 6, 0, 0)
        for key, text in (("zip_default", t("make_zip")), ("numbering_default", t("numbering")),
                          ("hide_versions_default", t("hide_versions")),
                          ("translit_filenames", t("s_translit"))):
            cb = CheckBox(text)
            cb.setChecked(bool(s.get(key)))
            cb.toggled.connect(lambda on, k=key: self._default_changed(k, bool(on)))
            defaults.addWidget(cb)
        form.addRow(t("s_defaults"), defaults)

        # yuklashlar va dastur xatti-harakati (har biri standart qiymati bilan config.DEFAULTS da)
        behavior = QVBoxLayout()
        behavior.setSpacing(8)
        behavior.setContentsMargins(0, 6, 0, 0)
        self.cbs: dict[str, CheckBox] = {}
        for key, text in self.behavior_options():
            cb = CheckBox(text)
            cb.setChecked(bool(s.get(key)))
            cb.toggled.connect(lambda on, k=key: self._behavior(k, bool(on)))
            if key == "run_in_background":
                cb.setToolTip(t("s_background_hint"))
            behavior.addWidget(cb)
            self.cbs[key] = cb
        gform.addRow(t("s_behavior"), behavior)

        for key, f in (("download", form), ("general", gform), ("account", aform)):
            self.tab_lays[key].addLayout(f)

        # "Yangilanish": ikki ustun - yt-dlp | dastur
        ucols = QHBoxLayout()
        upd_l, upd_r = QVBoxLayout(), QVBoxLayout()
        for c in (upd_l, upd_r):
            c.setSpacing(10)
            ucols.addLayout(c, 1)
        self.tab_lays["update"].addLayout(ucols)
        self.upd_cols = (ucols, upd_l, upd_r)
        # yt-dlp
        upd_l.addWidget(label(t("s_ytdlp"), "H3", wrap=True))
        # versiya uchun yt_dlp paketini import qilish ~0.6 s: oyna ochilishini kutdirmasin, fonda o'qiladi
        self.lbl_ver = label(t("s_ytdlp_ver", v=f"… ({ctx.ytdlp_source})"), "Muted")
        upd_l.addWidget(self.lbl_ver)

        def _ver(v, lbl=self.lbl_ver, src=ctx.ytdlp_source):
            try:
                lbl.setText(t("s_ytdlp_ver", v=f"{v} ({src})"))
            except RuntimeError:  # sahifa qayta qurilgan (til/mavzu o'zgardi)
                pass

        # oyna chizilib, bosh sahifa yuklanishi boshlangandan keyin
        QTimer.singleShot(2000, lambda: run_async(updater.current_version, on_done=_ver))
        ff, js = find_tool("ffmpeg"), find_tool("deno")
        upd_l.addWidget(label(t("s_tools", ff=t("found") if ff else t("missing"),
                                   js=t("found") if js else t("missing")), "Small", wrap=True))
        self.btn_upd = button(t("s_update"), "Primary", "download")
        self.btn_upd.clicked.connect(self.update_ytdlp)
        self.lbl_upd = label("", "Muted", wrap=True)
        cb_start = CheckBox(t("s_check_start"))
        cb_start.setChecked(bool(s.get("check_ytdlp_on_start")))
        cb_start.toggled.connect(lambda on: s.set("check_ytdlp_on_start", bool(on)))
        self.btn_restart = button(t("restart_btn"), "Primary")
        self.btn_restart.clicked.connect(lambda: self.ctx.restart_app())
        self.btn_restart.hide()
        if getattr(ctx.app_ctx, "ytdlp_pending", ""):
            self._show_pending(ctx.app_ctx.ytdlp_pending)
        row2 = QHBoxLayout()
        row2.addWidget(self.btn_upd)
        row2.addWidget(self.btn_restart)
        row2.addStretch(1)
        upd_l.addLayout(row2)
        upd_l.addWidget(cb_start)
        upd_l.addWidget(self.lbl_upd)

        # dastur yangilanishi (faqat o'zgargan fayllar yuklanadi)
        upd_r.addWidget(label(t("s_app_update"), "H3", wrap=True))
        upd_r.addWidget(label(t("app_ver", v=APP_VERSION), "Muted"))
        self.btn_app = button("", "Primary")
        self.btn_app.clicked.connect(self._app_clicked)
        self.lbl_app = label("", "Muted", wrap=True)
        row3 = QHBoxLayout()
        row3.addWidget(self.btn_app)
        row3.addStretch(1)
        upd_r.addLayout(row3)
        upd_r.addWidget(self.lbl_app)
        cb_app = CheckBox(t("app_check_auto"))
        cb_app.setChecked(bool(s.get("check_app_update")))
        cb_app.toggled.connect(lambda on: s.set("check_app_update", bool(on)))
        upd_r.addWidget(cb_app)
        self.btn_about = button(t("about_btn"), None, "info")
        self.btn_about.clicked.connect(lambda: ctx.open_about())
        self.btn_news = button(t("news_btn"), None, "report")
        self.btn_news.clicked.connect(lambda: ctx.open_whats_new(force=True))
        row4 = QHBoxLayout()
        row4.addWidget(self.btn_about)
        row4.addWidget(self.btn_news)
        row4.addStretch(1)
        upd_r.addLayout(row4)
        self.app_update = getattr(ctx.app_ctx, "app_update", None)
        if self.app_update is not None:
            self.app_update.changed.connect(self._app_changed)
        self._app_changed()
        upd_l.addStretch(1)
        upd_r.addStretch(1)
        self.tab_lays["update"].addWidget(ElideLabel(
            f"{APP_NAME} {APP_VERSION} · Python · PySide6 · yt-dlp · ytmusicapi · ffmpeg · mutagen", "Small"))
        self._build_clean(self.tab_lays["clean"])
        for v in self.tab_lays.values():
            v.addStretch(1)
        for w in self.tabs.findChildren(QComboBox) + self.tabs.findChildren(QSpinBox):
            w.installEventFilter(self)
        self.show_tab(0)

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Type.Wheel:      # sahifa aylantirilganda sozlama bexosdan o'zgarmasin
            e.ignore()
            return True
        return super().eventFilter(obj, e)

    def _sync_theme(self):
        self.cmb_theme.blockSignals(True)
        self.cmb_theme.setCurrentIndex(self.cmb_theme.findData(self.ctx.settings.get("theme")))
        self.cmb_theme.blockSignals(False)

    # ------------------------------------------------------------------ bo'limlar
    def show_tab(self, i):
        if isinstance(i, str):
            i = TABS.index(i)
        self.tabs.setCurrentIndex(i)
        self.tab_grp.button(i).setChecked(True)

    def current_tab(self) -> str:
        return TABS[self.tabs.currentIndex()]

    def apply_scale(self):
        super().apply_scale()
        self.split.setSpacing(px(14))
        self.nav.setFixedWidth(px(150))
        for f in self.forms:
            f.setSpacing(px(9))
        for v in self.tab_lays.values():
            v.setContentsMargins(px(16), px(10), px(12), px(10))
            v.setSpacing(px(13))
        self.upd_cols[0].setSpacing(px(32))

    # ------------------------------------------------------------------ jurnal
    def _build_log(self, gform):
        lbox = QVBoxLayout()
        lbox.setSpacing(6)
        self.btn_log = button(t("log_open"), None, "folder")
        self.btn_log.clicked.connect(self.open_log)
        lrow = QHBoxLayout()
        lrow.addWidget(self.btn_log)
        lrow.addStretch(1)
        lbox.addLayout(lrow)
        self.lbl_log = label(t("log_hint"), "Small", wrap=True)
        lbox.addWidget(self.lbl_log)
        gform.addRow(t("s_log"), lbox)

    def log_path(self) -> str:
        from app.paths import data_dir
        return os.path.join(data_dir(), "error.log")

    def open_log(self):
        """error.log Explorer'da belgilangan holda ochiladi (yuborish oson bo'lsin)."""
        path = self.log_path()
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            self.lbl_log.setText(t("log_empty"))
            return
        self.lbl_log.setText(path)
        from .downloads_page import open_folder
        open_folder(path)

    # ------------------------------------------------------------------ tozalash
    def _build_clean(self, lay):
        from app.cleanup import KEYS
        lay.addWidget(label(t("clean_hint"), "Muted", wrap=True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        self.clean_rows: dict[str, dict] = {}
        for r, key in enumerate(KEYS):
            name = label(t("clean_" + key))
            path = ElideLabel("", "Small")       # uzun yo'l bir qatorda, "…" bilan
            path.setOpenExternalLinks(True)
            path.setToolTip(t("clean_open"))
            size = label(t("clean_scanning"), "Muted")
            btn = button(t("clean_btn"), "Compact")
            btn.setEnabled(False)
            btn.clicked.connect(lambda _=False, k=key: self.clean([k]))
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(name)
            col.addWidget(path)
            grid.addLayout(col, r, 0)
            grid.addWidget(size, r, 1)
            grid.addWidget(btn, r, 2)
            self.clean_rows[key] = {"path": path, "size": size, "btn": btn}
        grid.setColumnStretch(0, 1)
        lay.addLayout(grid)
        self.lbl_clean = label("", "Muted")
        self.btn_clean_refresh = button(t("clean_refresh"))
        self.btn_clean_refresh.clicked.connect(self.scan_clean)
        self.btn_clean_all = button(t("clean_all"), "Primary")
        self.btn_clean_all.setEnabled(False)
        self.btn_clean_all.clicked.connect(lambda: self.clean(list(KEYS)))
        row = QHBoxLayout()
        row.addWidget(self.lbl_clean, 1)
        row.addWidget(self.btn_clean_refresh)
        row.addWidget(self.btn_clean_all)
        lay.addWidget(hsep())
        lay.addLayout(row)
        self.spots: dict = {}
        QTimer.singleShot(2500, self.scan_clean)   # oyna ochilishini sekinlashtirmasin

    def _clean_args(self):
        m = self.ctx.manager
        return {it.uid for b in m.batches for it in b.items}, m.active()

    def scan_clean(self, msg: str = ""):
        from app.cleanup import scan
        self.btn_clean_all.setEnabled(False)
        self.btn_clean_refresh.setEnabled(False)
        self.lbl_clean.setText(t("clean_scanning"))
        keep, busy = self._clean_args()

        def done(spots):
            try:
                self._show_spots(spots, msg)
            except RuntimeError:  # sahifa qayta qurilgan
                pass

        run_async(scan, keep, busy, on_done=done)

    def _show_spots(self, spots, msg: str = ""):
        from PySide6.QtCore import QUrl
        from app.rate import fmt_size
        self.spots = {s.key: s for s in spots}
        for s in spots:
            row = self.clean_rows[s.key]
            url = QUrl.fromLocalFile(s.path).toString()
            row["path"].set_link(url, os.path.normpath(s.path), "text2")
            row["size"].setText(fmt_size(s.size))
            row["btn"].setEnabled(s.size > 0)
        total = sum(s.size for s in spots)
        text = t("clean_total", size=fmt_size(total))
        self.lbl_clean.setText(f"{msg} · {text}" if msg else text)
        self.btn_clean_all.setEnabled(total > 0)
        self.btn_clean_refresh.setEnabled(True)

    def clean(self, keys: list[str]):
        from app.cleanup import clean, scan
        from app.rate import fmt_size
        for r in self.clean_rows.values():
            r["btn"].setEnabled(False)
        self.btn_clean_all.setEnabled(False)
        self.btn_clean_refresh.setEnabled(False)
        self.lbl_clean.setText(t("clean_scanning"))
        keep, busy = self._clean_args()

        def work():
            # o'chirishdan oldin qayta ko'riladi: shu orada navbatga qo'shilganlar o'chib ketmasin
            spots = {s.key: s for s in scan(keep, busy)}
            freed = sum(clean(spots[k]) for k in keys if k in spots)
            return freed, scan(keep, busy)

        def done(res):
            freed, spots = res
            msg = t("clean_done", size=fmt_size(freed))
            try:
                self._show_spots(spots, msg)
                self.ctx.toast(msg)
            except RuntimeError:
                pass

        run_async(work, on_done=done)

    @staticmethod
    def behavior_options() -> list[tuple[str, str]]:
        from app import autostart
        opts = [("auto_resume", t("s_auto_resume")), ("normalize", t("s_normalize")), ("notify", t("s_notify")),
                ("run_in_background", t("s_background"))]
        if autostart.supported():
            opts.append(("autostart", t("s_autostart")))
        return opts

    def _behavior(self, key: str, on: bool):
        if key == "autostart":
            from app import autostart
            if not autostart.set_enabled(on):
                self.ctx.toast(t("autostart_fail"), error=True)
                self.cbs[key].blockSignals(True)
                self.cbs[key].setChecked(not on)
                self.cbs[key].blockSignals(False)
                return
        self.ctx.settings.set(key, on)

    def _apply_rate(self):
        from app import downloader
        st = self.ctx.settings
        downloader.set_rate_limit(st.get("rate_limit_kbs"), st.get("parallel"))

    def _parallel(self, v):
        self.ctx.settings.set("parallel", int(v))
        self._apply_rate()

    def _rate(self, i):
        self.ctx.settings.set("rate_limit_kbs", int(self.cmb_rate.itemData(i)))
        self._apply_rate()

    def _on_exists(self, i):
        from app import downloader
        val = self.cmb_exists.itemData(i)
        self.ctx.settings.set("on_exists", val)
        downloader.ON_EXISTS = val

    def set_after_all(self, key: str):
        """Tashqaridan (masalan, amal bajarilgach "none" ga qaytarish) - signal yubormasdan."""
        self.cmb_after.blockSignals(True)
        self.cmb_after.setCurrentIndex(max(0, self.cmb_after.findData(key)))
        self.cmb_after.blockSignals(False)

    def _cookies(self, i):
        from app import downloader
        val = self.cmb_cookies.itemData(i)
        if val == "file" and not os.path.isfile(self.ctx.settings.get("cookies_file") or ""):
            if not self._choose_cookie_file():  # fayl tanlanmadi: oldingi tanlovga qaytish
                self.cmb_cookies.blockSignals(True)
                self.cmb_cookies.setCurrentIndex(max(0, self.cmb_cookies.findData(
                    self.ctx.settings.get("cookies_browser"))))
                self.cmb_cookies.blockSignals(False)
                return
        self.ctx.settings.set("cookies_browser", val)
        downloader.COOKIES_BROWSER = val
        self._cookie_hint()
        self._login_source_changed()

    def _login_source_changed(self):
        """Kukilar manbai qo'lda o'zgardi: "YouTube'ga kirish" holati (tugmalar) yangilansin."""
        if self.yt is not None:
            self.yt.changed.emit()
        else:
            self._yt_changed()

    def _choose_cookie_file(self) -> bool:
        from app import downloader
        from app.cookies import clear_copies
        start = self.ctx.settings.get("cookies_file") or os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(self, t("cookies_choose"), start, "cookies.txt (*.txt);;* (*)")
        if not path:
            return False
        self.ctx.settings.set("cookies_file", path)
        self.ctx.settings.set("cookies_browser", "file")   # tekshiruvdan oldin saqlansin
        downloader.COOKIES_FILE, downloader.COOKIES_BROWSER = path, "file"
        clear_copies()
        if self.cmb_cookies.itemData(self.cmb_cookies.currentIndex()) != "file":
            self.cmb_cookies.blockSignals(True)
            self.cmb_cookies.setCurrentIndex(self.cmb_cookies.findData("file"))
            self.cmb_cookies.blockSignals(False)
        self._cookie_hint()
        self._login_source_changed()
        self.check_cookies()
        return True

    def _default_changed(self, key: str, on: bool):
        """Standart holat ochiq sahifalardagi shu katakka ham darhol o'tadi."""
        self.ctx.settings.set(key, on)
        name = {"zip_default": "cb_zip", "numbering_default": "cb_num", "hide_versions_default": "cb_hide"}.get(key)
        for w in self.window().findChildren(ActionBar) + self.window().findChildren(TrackPanel):
            cb = getattr(w, name or "", None)
            if cb is not None and not cb.isHidden():        # yashirin - bu sahifada filtr yo'q
                cb.setChecked(on)

    def _cookie_hint(self):
        from app.cookies import CHROMIUM
        val = self.ctx.settings.get("cookies_browser")
        self.btn_cookie_file.setVisible(val == "file")
        self.btn_cookie_check.setVisible(bool(val))
        if val == "file":
            text = t("cookies_file_now", path=self.ctx.settings.get("cookies_file") or "-")
        elif val in CHROMIUM:
            text = t("cookies_chromium_warn")
        elif not val:
            text = t("cookies_none_hint")
        else:
            text = ""
        set_state(self.lbl_cookies, "state", "")
        self.lbl_cookies.setText(text)

    def check_cookies(self):
        """Kukilarni fonda tekshiradi va natijani ko'rsatadi (qiymatlari ko'rsatilmaydi)."""
        from app.cookies import status
        val = self.ctx.settings.get("cookies_browser")
        self.lbl_cookies.setText(t("cookies_checking"))

        def done(st, lbl=self.lbl_cookies):
            if st["error"]:
                msg, ok = t("cookies_err_" + st["error"]), False
            elif not st["ok"]:
                msg, ok = t("cookies_no_youtube"), False
            elif not st["login"]:
                msg, ok = t("cookies_no_login", n=st["count"]), False
            else:
                msg, ok = t("cookies_ok", n=st["count"]), True
            try:
                lbl.setText(msg)
                set_state(lbl, "state", "ok" if ok else "err")
            except RuntimeError:
                pass

        run_async(status, val, self.ctx.settings.get("cookies_file") or "", on_done=done)

    def _choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, t("s_folder"), self.ed_dir.text())
        if d:
            self.ctx.settings.set("download_dir", d)
            self.ed_dir.setText(d)

    def _lang(self, i):
        self.ctx.settings.set("language", self.cmb_lang.itemData(i))
        self.ctx.change_language()

    def update_ytdlp(self, silent: bool = False):
        app_ctx = self.ctx.app_ctx
        pending = getattr(app_ctx, "ytdlp_pending", "")
        if pending:  # yangisi allaqachon yuklangan, faqat qayta ishga tushirish kerak
            self._show_pending(pending)
            if not silent:
                self.ctx.ytdlp_updated(pending)
            return
        if getattr(app_ctx, "ytdlp_updating", False):
            return
        app_ctx.ytdlp_updating = True
        self.btn_upd.setEnabled(False)
        self.lbl_upd.setText(t("upd_running", p=0))

        def alive(fn):
            def wrapper(*a):
                app_ctx.ytdlp_updating = False
                try:
                    fn(*a)
                except RuntimeError:  # oyna qayta qurilgan
                    pass
            return wrapper

        @alive
        def done(res):
            import time
            self.ctx.settings.set("ytdlp_last_check", time.time())
            self.btn_upd.setEnabled(True)
            updated, ver = res
            if updated:
                self._show_pending(ver)
                self.ctx.ytdlp_updated(ver)
                return
            msg = t("upd_latest", v=ver)
            self.lbl_upd.setText(msg)
            self.ctx.update_bar.show_progress(msg, busy=False)
            if not silent:
                self.ctx.toast(msg)

        @alive
        def fail(e):
            self.btn_upd.setEnabled(True)
            msg = t("upd_fail", e=friendly(e))
            self.lbl_upd.setText(msg)
            self.ctx.update_bar.show_progress(msg, busy=False)
            if not silent:
                self.ctx.toast(msg, error=True)

        def prog(p):
            try:
                self.lbl_upd.setText(t("upd_running", p=p))
                self.ctx.update_bar.show_progress(t("upd_running", p=p))
            except RuntimeError:
                pass

        run_async(updater.update, on_done=done, on_error=fail, on_progress=prog)

    def focus_cookies(self):
        """"YouTube'ga kirish" taklifidan kelinganda: hisob qatoriga o'tib, kirishni boshlaydi."""
        self.show_tab("account")
        self.btn_yt.setFocus()
        if self.yt is not None and self.yt.state != "running":
            self._yt_clicked()

    def _yt_clicked(self):
        if self.yt is None:
            return
        if self.yt.state == "running":
            self.yt.cancel()
        else:
            self.yt.start(self.cmb_browser.currentData() or "")

    def _yt_logout(self):
        if self.yt is not None:
            self.yt.logout()

    def _yt_changed(self):
        yt = self.yt
        running = bool(yt) and yt.state == "running"
        logged_in = bool(yt) and not running and yt.info() is not None
        self.btn_yt.setText(t("yt_cancel") if running else t("login_btn"))
        self.btn_yt.setEnabled(bool(yt))
        # kirilgan: faqat "Chiqish"; kirilmagan (yoki kirish jarayonida): faqat "Kirish"/"Bekor qilish"
        self.btn_yt.setVisible(not logged_in)
        self.cmb_browser.setEnabled(not running)
        self.cmb_browser.setVisible(not logged_in and self.cmb_browser.count() > 1)
        self.btn_yt_logout.setVisible(logged_in)
        self.lbl_yt.setText(yt.text() if yt else t("yt_not_connected"))
        ok = bool(yt) and yt.state == "idle" and yt.info() is not None
        err = bool(yt) and yt.state == "error"
        set_state(self.lbl_yt, "state", "ok" if ok else "err" if err else "")
        # pastdagi "kukilar manbai" ham yangilansin (kirish faylni ulaydi, chiqish o'chiradi)
        if hasattr(self, "cmb_cookies"):
            self.cmb_cookies.blockSignals(True)
            self.cmb_cookies.setCurrentIndex(max(0, self.cmb_cookies.findData(
                self.ctx.settings.get("cookies_browser"))))
            self.cmb_cookies.blockSignals(False)
            self._cookie_hint()

    def _app_changed(self):
        from .app_update import APPLY_FAILED, AVAILABLE, CHECKING, DOWNLOADING, READY
        au = self.app_update
        state = au.state if au else ""
        if state == AVAILABLE:
            self.btn_app.setText(t("upd_btn"))
        elif state == READY:
            self.btn_app.setText(t("restart_btn"))
        elif state == APPLY_FAILED:
            self.btn_app.setText(t("app_retry_btn"))
        else:
            self.btn_app.setText(t("app_check"))
        self.btn_app.setEnabled(bool(au and au.supported) and state not in (CHECKING, DOWNLOADING))
        self.lbl_app.setText(au.text() if au else t("app_dev"))

    def _app_clicked(self):
        from .app_update import APPLY_FAILED, AVAILABLE, READY
        au = self.app_update
        if au.state == AVAILABLE:
            au.download()
        elif au.state in (READY, APPLY_FAILED):
            self.ctx.restart_app()
        else:
            au.check(silent=False)

    def _show_pending(self, ver: str):
        self.lbl_upd.setText(t("upd_restart_msg", v=ver))
        self.btn_restart.show()
