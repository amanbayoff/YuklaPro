"""Sahifalar: Bosh (Top), Qidiruv, Artist."""
from __future__ import annotations

import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QComboBox, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from app.errors import friendly
from app.i18n import t

from .async_util import run_async
from .carousel import Carousel
from .images import ImageLoader
from .track_list import ActionBar, TrackPanel
from .scale import px, set_icon
from .widgets import ElideLabel, button, draw_image, label, set_state


class ScrollPage(QWidget):
    """Sahifa: aylanmaydi (moslashuvchan oyna - hammasi oynaga sig'adi, ui/scale.py); faqat uzun qo'shiq
    ro'yxatlari o'z ichida aylanadi. Pastda doimiy ActionBar. (Nomi tarixiy: avval butun sahifa aylanardi.)"""

    MARGINS = (22, 14, 22, 12)
    SPACING = 10

    def __init__(self, ctx, with_actions: bool = True, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.body = QWidget()
        self.body.setObjectName("ScrollBody")
        self.lay = QVBoxLayout(self.body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.body, 1)
        self.foot = QHBoxLayout()
        outer.addLayout(self.foot)
        self.actions = None
        if with_actions:
            self._set_actions(ActionBar(ctx.settings))

    def _set_actions(self, bar: ActionBar):
        self.actions = bar
        self.foot.addWidget(bar)

    def apply_scale(self):
        """Masshtab o'zgardi (MainWindow): chekkalar va oraliqlar."""
        left, top, right, bottom = (px(m) for m in self.MARGINS)
        self.lay.setContentsMargins(left, top, right, px(self.SPACING) if self.actions else bottom)
        self.foot.setContentsMargins(left, 0, right, bottom if self.actions else 0)
        self.lay.setSpacing(px(self.SPACING))
        if self.actions:
            self.actions.apply_scale()
        for car in self.findChildren(Carousel):
            car.relayout()
        for panel in self.findChildren(TrackPanel):
            panel.apply_scale()

    def make_panel(self, show_filter=True) -> TrackPanel:
        panel = TrackPanel(self.ctx, self.ctx.settings, show_filter=show_filter)
        panel.play_requested.connect(self.ctx.play)
        panel.artist_requested.connect(self.ctx.open_artist)
        if self.actions:
            self.actions.attach(panel)
        return panel

    def status_row(self):
        """Yuklanish/xato holati uchun qator: matn + 'qayta urinish'."""
        from .spinner import Spinner
        self.status = label("", "Muted", wrap=True)
        self.spinner = Spinner(18)
        self.btn_retry = button(t("retry"))
        self.btn_retry.hide()
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        row.addWidget(self.spinner)
        row.addWidget(self.status, 1)
        row.addWidget(self.btn_retry)
        return row

    def show_loading(self, text: str | None = None, busy: bool = True):
        """busy=False - yakuniy xabar ("topilmadi"): aylanuvchi belgi chiqmaydi."""
        set_state(self.status, "state", "")
        self.status.setText(text or t("loading"))
        self.status.show()
        self.spinner.start() if busy else self.spinner.stop()
        self.btn_retry.hide()

    def show_error(self, msg: str):
        self.status.setText("⚠ " + msg)
        set_state(self.status, "state", "err")
        self.status.show()
        self.spinner.stop()
        self.btn_retry.show()

    def hide_status(self):
        self.status.hide()
        self.spinner.stop()
        self.btn_retry.hide()


# ====================================================================== Bosh sahifa
TOP_CHOICES = (10, 50, 100, 0)   # 0 - "Trenddagi" (hozir trendda)


class HomePage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent=parent)
        self._req = 0
        self.country = ctx.settings.get("home_country")
        self.top = int(ctx.settings.get("home_top"))   # 10 | 50 | 100 | 0 = trenddagi qo'shiqlar
        if self.top not in TOP_CHOICES:
            self.top = 50

        self.h1 = ElideLabel(t("top_songs"), "H1")
        self.src = ElideLabel("", "Small")
        titles = QVBoxLayout()
        titles.setSpacing(1)
        titles.addWidget(self.h1)
        titles.addWidget(self.src)
        self.cmb_country = QComboBox()
        for code in ("UZ", "KZ", "RU"):
            self.cmb_country.addItem(t(f"country_{code}"), code)
        self.cmb_country.setCurrentIndex(max(0, self.cmb_country.findData(self.country)))
        self.cmb_country.setAccessibleName(t("country"))
        self.cmb_top = QComboBox()
        for n in TOP_CHOICES:
            self.cmb_top.addItem(f"Top {n}" if n else t("trend_chip"), n)
        self.cmb_top.setItemData(self.cmb_top.count() - 1, t("trend_tip"), Qt.ItemDataRole.ToolTipRole)
        self.cmb_top.setCurrentIndex(self.cmb_top.findData(self.top))
        self.cmb_top.setAccessibleName(t("top_songs"))
        self.btn_refresh = button("", "Box", "reload", t("trend_refresh"))
        set_icon(self.btn_refresh, 18)
        self.btn_refresh.setAccessibleName(t("trend_refresh"))
        self.btn_refresh.clicked.connect(self.refresh)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addLayout(titles, 1)
        for w in (self.cmb_country, self.cmb_top, self.btn_refresh):
            head.addWidget(w)
        self.lay.addLayout(head)
        self.lay.addLayout(self.status_row())

        self.artists = Carousel(t("top_artists"), round_=True)
        self.artists.item_clicked.connect(lambda d: ctx.open_artist(d["browseId"], d.get("name", "")))
        self.artists.hide()
        self.lay.addWidget(self.artists)
        self.panel = self.make_panel()
        self.lay.addWidget(self.panel, 1)
        if self.actions:
            self.actions.download.connect(self._download)

        self.cmb_country.activated.connect(self._country)
        self.cmb_top.activated.connect(self._top)
        self.btn_retry.clicked.connect(self.load)

    def _country(self, _i):
        self.country = self.cmb_country.currentData()
        self.ctx.settings.set("home_country", self.country)
        self.load()

    @property
    def trend(self) -> bool:
        return self.top == 0

    def _top(self, _i):
        self.top = int(self.cmb_top.currentData())
        self.ctx.settings.set("home_top", self.top)
        self.load()

    def load(self):
        self._req += 1
        req = self._req
        self.show_loading()
        head = t("trend_songs") if self.trend else f"{t('top_songs')} · Top {self.top}"
        self.h1.setText(f"{head} · {t('country_' + self.country)}")
        self.src.setText("")
        self.panel.set_tracks([])
        self.btn_refresh.setVisible(self.trend)
        self.btn_refresh.setEnabled(True)
        if self.trend:
            fn, args = self.ctx.ytm.trending, (self.country,)
        else:
            fn, args = self.ctx.ytm.charts, (self.country, self.top)
        run_async(fn, *args,
                  on_done=lambda r, q=req: self._loaded(q, r),
                  on_error=lambda e, q=req: self._failed(q, e))

    def refresh(self):
        """🔄 (faqat trendda): keshni chetlab qayta oladi. Xato bo'lsa ko'rinib turgan ro'yxat qoladi."""
        self._req += 1
        req = self._req
        self.show_loading()
        self.btn_refresh.setEnabled(False)
        run_async(self.ctx.ytm.trending, self.country, fresh=True,
                  on_done=lambda r, q=req: self._loaded(q, r),
                  on_error=lambda e, q=req: self._refresh_failed(q, e))

    def _refresh_failed(self, req, err):
        if req != self._req:
            return
        self.btn_refresh.setEnabled(True)
        if not self.panel.model.all:
            self._failed(req, err)
            return
        self.hide_status()
        self.ctx.toast(friendly(err), error=True)

    def _loaded(self, req, res):
        if req != self._req:
            return
        self.hide_status()
        self.btn_refresh.setEnabled(True)
        for tr in res["tracks"]:
            tr.checked = False
        self.panel.set_tracks(res["tracks"] if self.trend else res["tracks"][: self.top])
        self.src.setText(t("source", src=f"{res['source']} ({t('method_' + res['method'])})"))
        self.artists.set_items(res.get("artists") or [])

    def _failed(self, req, err):
        if req != self._req:
            return
        self.artists.set_items([])       # boshqa davlatning artistlari qolib ketmasin
        self.show_error(friendly(err))

    def _download(self, tracks, zip_, num, force):
        head = t("trend_songs") if self.trend else f"Top {self.top}"
        name = f"{head} {t('country_' + self.country)} {datetime.date.today():%Y-%m-%d}"
        self.ctx.download(tracks, name, zip_, num, force)


# ====================================================================== Qidiruv
class SearchPage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent=parent)
        self._req = 0
        self.query = ""
        self.h1 = ElideLabel(t("nav_search"), "H1")
        self.lay.addWidget(self.h1)
        self.lay.addLayout(self.status_row())
        self.status.setText(t("search_hint"))
        self.artists = Carousel(t("artists"), round_=True)
        self.artists.item_clicked.connect(lambda d: ctx.open_artist(d["browseId"], d.get("name", "")))
        self.artists.hide()
        self.lay.addWidget(self.artists)
        self.panel = self.make_panel()
        self.lay.addWidget(self.panel, 1)
        self.actions.download.connect(
            lambda tr, z, n, f: ctx.download(tr, self.query or t("nav_search"), z, n, f))
        self.btn_retry.clicked.connect(lambda: self.search(self.query))

    def search(self, query: str):
        query = (query or "").strip()
        if not query:
            return
        self.query = query
        self._req += 1
        req = self._req
        self.h1.setText(f"“{query}”")
        self.artists.set_items([])       # yangi so'rov nomi ostida eski natijalar turmasin
        self.panel.set_tracks([])
        self.show_loading(t("searching"))
        run_async(self.ctx.ytm.search, query,
                  on_done=lambda r, q=req: self._loaded(q, r),
                  on_error=lambda e, q=req: self._failed(q, e))

    def _loaded(self, req, res):
        if req != self._req:
            return
        arts, tracks = res["artists"], res["tracks"]
        if not arts and not tracks:
            self.show_loading(t("nothing_found"), busy=False)
        else:
            self.hide_status()
        self.artists.set_items(arts)
        self.panel.set_tracks(tracks)
        self.panel.view.scrollToTop()

    def _failed(self, req, err):
        if req != self._req:
            return
        self.show_error(friendly(err))


# ====================================================================== Artist
class ArtistHeader(QWidget):
    BASE = 68

    def __init__(self, parent=None):
        super().__init__(parent)
        self.url = ""
        self.set_size(self.BASE)
        ImageLoader.instance().loaded.connect(self._loaded)

    def set_size(self, n: int):
        self.setFixedSize(n, n)
        self.update()

    def set_url(self, url):
        self.url = url
        self.update()

    def _loaded(self, u):
        if u == self.url:
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        n = self.width()
        draw_image(p, QRectF(0, 0, n, n), ImageLoader.instance().get(self.url), circle=True,
                   placeholder="☺")


class ArtistPage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent=parent)
        self._req = 0
        self.browse_id = ""
        self.name = ""
        self.btn_back = button(t("back"), None, "back")
        set_icon(self.btn_back, 16)
        self.btn_back.clicked.connect(ctx.go_back)

        self.photo = ArtistHeader()
        self.h1 = ElideLabel("", "H1")
        self.sub = ElideLabel("", "Small")
        self.btn_dl_all = button(t("dl_all"), "Primary", "download")
        self.btn_dl_all.clicked.connect(lambda: self.actions._all())
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addStretch(1)
        info.addWidget(self.h1)
        info.addWidget(self.sub)
        info.addStretch(1)
        hero = QFrame()
        hero.setObjectName("Card")
        head = QHBoxLayout(hero)
        self.hero_lay = head
        head.addWidget(self.btn_back)
        head.addWidget(self.photo)
        head.addLayout(info, 1)
        head.addWidget(self.btn_dl_all)
        self.lay.addWidget(hero)
        self.lay.addLayout(self.status_row())

        self.albums = Carousel(t("albums_singles"), header=True)
        self.albums.item_clicked.connect(self._album_clicked)
        self.albums.hide()
        self.lay.addWidget(self.albums)
        self.btn_alb_clear = button("", "Compact")      # tanlangan albom filtri: bosilsa olib tashlanadi
        self.btn_alb_clear.hide()
        self.btn_alb_clear.clicked.connect(lambda: self._set_album(""))
        self.albums.head.addWidget(self.btn_alb_clear)
        self.panel = self.make_panel()
        self.lay.addWidget(self.panel, 1)
        self.actions.download.connect(lambda tr, z, n, f: ctx.download(tr, self.name, z, n, f))
        self.btn_retry.clicked.connect(lambda: self.open(self.browse_id, self.name))

    def apply_scale(self):
        super().apply_scale()
        self.photo.set_size(px(ArtistHeader.BASE))
        self.hero_lay.setContentsMargins(px(12), px(8), px(12), px(8))
        self.hero_lay.setSpacing(px(14))

    def open(self, browse_id: str, name: str = ""):
        self.browse_id, self.name = browse_id, name
        self._req += 1
        req = self._req
        self.h1.setText(name or "…")
        self.sub.setText("")
        self.photo.set_url("")
        self.albums.set_items([])
        self._set_album("")
        self.panel.set_tracks([])
        self.btn_dl_all.setEnabled(False)
        self.show_loading()
        self.panel.view.scrollToTop()
        run_async(self.ctx.ytm.artist, browse_id,
                  on_done=lambda r, q=req: self._loaded(q, r),
                  on_error=lambda e, q=req: self._failed(q, e),
                  on_progress=lambda msg, q=req: self._progress(q, msg))

    def _progress(self, req, msg):
        if req == self._req:
            self.show_loading(msg)

    def _loaded(self, req, res):
        if req != self._req:
            return
        self.hide_status()
        self.name = res["name"] or self.name
        self.h1.setText(self.name)
        tracks = res["tracks"]
        parts = []
        if res.get("subscribers"):
            parts.append(t("subscribers", n=res["subscribers"]))
        parts.append(t("songs_count", n=len(tracks)))
        dups = res.get("raw_count", len(tracks)) - len(tracks)
        if dups > 0:
            parts.append(t("dups_removed", n=dups))
        self.sub.setText(" • ".join(parts))
        self.photo.set_url(res.get("thumb", ""))
        albums = [dict(a, subtitle=" • ".join(x for x in (a.get("type"), a.get("year")) if x))
                  for a in res.get("albums", [])]
        self.albums.set_items(albums)
        self.panel.set_tracks(tracks)
        self.btn_dl_all.setEnabled(bool(tracks))

    def _failed(self, req, err):
        if req != self._req:
            return
        self.show_error(friendly(err))

    def _album_clicked(self, d):
        bid = d.get("browseId", "")
        if self.panel.model.album_filter == bid:
            self._set_album("")
        else:
            self._set_album(bid, d.get("title", ""), d.get("tracks") or [])

    def _set_album(self, bid: str, title: str = "", tracks: list = ()):
        self.panel.model.set_album_filter(bid, tracks)
        self.albums.set_selected(bid)
        self.btn_alb_clear.setVisible(bool(bid))
        if bid:
            self.btn_alb_clear.setText(t("album_filter", name=title))
