"""Sahifalar: Bosh (Top), Qidiruv, Artist."""
from __future__ import annotations

import datetime

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QButtonGroup, QHBoxLayout, QVBoxLayout, QWidget)

from app.errors import friendly
from app.i18n import t

from .async_util import run_async
from .carousel import Carousel
from .images import ImageLoader
from .track_list import ActionBar, TrackPanel
from .scale import px
from .widgets import ElideLabel, button, draw_image, label


class ScrollPage(QWidget):
    """Sahifa: aylanmaydi (moslashuvchan oyna - hammasi oynaga sig'adi, ui/scale.py); faqat uzun qo'shiq
    ro'yxatlari o'z ichida aylanadi. Pastda doimiy ActionBar. (Nomi tarixiy: avval butun sahifa aylanardi.)"""

    MARGINS = (36, 18, 36, 28)
    SPACING = 18

    def __init__(self, ctx, with_actions: bool = True, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.body = QWidget()
        self.body.setObjectName("ScrollBody")
        self.lay = QVBoxLayout(self.body)
        self.lay.setContentsMargins(*self.MARGINS)
        self.lay.setSpacing(self.SPACING)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.body, 1)
        self.actions = None
        if with_actions:
            self.actions = ActionBar(ctx.settings)
            outer.addWidget(self.actions)

    def apply_scale(self):
        """Masshtab o'zgardi (MainWindow): chekkalar va oraliqlar."""
        self.lay.setContentsMargins(*(px(m) for m in self.MARGINS))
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
        self.status.setObjectName("Muted")
        self.status.setStyleSheet("")
        self.status.setText(text or t("loading"))
        self.status.show()
        self.spinner.start() if busy else self.spinner.stop()
        self.btn_retry.hide()

    def show_error(self, msg: str):
        self.status.setText("⚠ " + msg)
        self.status.setStyleSheet("color: #ff5c5c;")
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

        chips = QHBoxLayout()
        chips.setSpacing(10)
        self.cgroup = QButtonGroup(self)
        for code in ("UZ", "KZ", "RU"):
            b = button(t(f"country_{code}"), "Chip")
            b.setCheckable(True)
            b.setChecked(code == self.country)
            b.setProperty("code", code)
            self.cgroup.addButton(b)
            chips.addWidget(b)
        chips.addStretch(1)
        self.tgroup = QButtonGroup(self)
        for n in TOP_CHOICES:
            b = button(f"Top {n}" if n else t("trend_chip"), "Chip")
            if not n:
                b.setToolTip(t("trend_tip"))
            b.setCheckable(True)
            b.setChecked(n == self.top)
            b.setProperty("n", n)
            self.tgroup.addButton(b)
            chips.addWidget(b)
        self.lay.addLayout(chips)

        self.h1 = ElideLabel(t("top_songs"), "H1")
        self.src = ElideLabel("", "Muted")
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(self.h1)
        titles.addWidget(self.src)
        self.btn_refresh = button("", "Icon", "reload", t("trend_refresh"))
        self.btn_refresh.setAccessibleName(t("trend_refresh"))
        self.btn_refresh.clicked.connect(self.refresh)
        head = QHBoxLayout()
        head.addLayout(titles, 1)
        head.addWidget(self.btn_refresh)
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

        self.cgroup.buttonClicked.connect(self._country)
        self.tgroup.buttonClicked.connect(self._top)
        self.btn_retry.clicked.connect(self.load)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.artists.set_limit(int(self.height() * 0.17))   # kichik oynada ro'yxatga joy qolsin

    def _country(self, b):
        self.country = b.property("code")
        self.ctx.settings.set("home_country", self.country)
        self.load()

    @property
    def trend(self) -> bool:
        return self.top == 0

    def _top(self, b):
        self.top = int(b.property("n"))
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
        self.songs_h = label(t("songs"), "H2")
        self.songs_h.hide()
        self.lay.addWidget(self.songs_h)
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
        self.songs_h.setVisible(bool(tracks))
        self.panel.set_tracks(tracks)
        self.panel.view.scrollToTop()

    def _failed(self, req, err):
        if req != self._req:
            return
        self.show_error(friendly(err))


# ====================================================================== Artist
class ArtistHeader(QWidget):
    BASE = 168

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
        self.btn_back = button(t("back"), "Link", "back")
        self.btn_back.clicked.connect(ctx.go_back)
        self.lay.addWidget(self.btn_back, 0, Qt.AlignmentFlag.AlignLeft)

        self.photo = ArtistHeader()
        self.h1 = ElideLabel("", "H1")
        self.sub = ElideLabel("", "Muted")
        self.btn_dl_all = button(t("dl_all"), "Primary", "download")
        self.btn_dl_all.clicked.connect(lambda: self.actions._all())
        info = QVBoxLayout()
        info.setSpacing(6)
        info.addStretch(1)
        info.addWidget(self.h1)
        info.addWidget(self.sub)
        info.addSpacing(10)
        info.addWidget(self.btn_dl_all, 0, Qt.AlignmentFlag.AlignLeft)
        info.addStretch(1)
        head = QHBoxLayout()
        head.setSpacing(28)
        head.addWidget(self.photo)
        head.addLayout(info, 1)
        self.lay.addLayout(head)
        self.lay.addLayout(self.status_row())

        self.albums = Carousel(t("albums_singles"))
        self.albums.item_clicked.connect(self._album_clicked)
        self.albums.hide()
        self.lay.addWidget(self.albums)
        songs_head = QHBoxLayout()
        self.songs_h = label(t("all_songs"), "H2")
        self.btn_alb_clear = button("", "Chip")
        self.btn_alb_clear.hide()
        self.btn_alb_clear.clicked.connect(lambda: self._set_album(""))
        songs_head.addWidget(self.songs_h)
        songs_head.addSpacing(12)
        songs_head.addWidget(self.btn_alb_clear)
        songs_head.addStretch(1)
        self.lay.addLayout(songs_head)
        self.panel = self.make_panel()
        self.lay.addWidget(self.panel, 1)
        self.actions.download.connect(lambda tr, z, n, f: ctx.download(tr, self.name, z, n, f))
        self.btn_retry.clicked.connect(lambda: self.open(self.browse_id, self.name))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # rasm va albomlar oyna balandligiga qarab: kichik oynada qo'shiqlar ro'yxatiga joy qolsin
        self.photo.set_size(max(px(64), min(px(ArtistHeader.BASE), int(self.height() * 0.2))))
        self.albums.set_limit(int(self.height() * 0.17))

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
        self._set_album("" if self.panel.model.album_filter == bid else bid, d.get("title", ""))

    def _set_album(self, bid: str, title: str = ""):
        self.panel.model.set_album_filter(bid)
        self.albums.set_selected(bid)
        self.btn_alb_clear.setVisible(bool(bid))
        if bid:
            self.btn_alb_clear.setText(t("album_filter", name=title))
