"""Qo'shiqlar ro'yxati: model + delegate (tez chiziladi, yuzlab qatorda ham qotmaydi)."""
from __future__ import annotations

from PySide6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QPoint, QRect, QRectF, QSize, Qt,
                            Signal)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QListView, QMenu,
                               QStyle, QStyledItemDelegate, QToolTip, QVBoxLayout, QWidget)

from app.i18n import t
from app.models import ST_CANCEL, ST_DONE, ST_ERR, ST_RUN, ST_SKIP, ST_WAIT, Track

from . import icons
from .images import ImageLoader
from .theme import C, qc
from .scale import factor, px
from .widgets import button, draw_image, label


def row_h() -> int:
    return px(ROW_H)

ROW_H = 64            # asosiy (1.0 masshtabdagi) qator balandligi; haqiqiysi - row_h()
TrackRole = Qt.ItemDataRole.UserRole + 1


class TrackModel(QAbstractListModel):
    selection_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.all: list[Track] = []
        self.rows: list[Track] = []
        self.hide_versions = False
        self.album_filter: str = ""
        self._index: dict[str, list[int]] = {}
        self._thumb_rows: dict[str, list[int]] = {}
        ImageLoader.instance().loaded.connect(self._img_loaded)

    # ---------------------------------------------------------------- Qt
    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        tr = self.rows[index.row()]
        if role == TrackRole:
            return tr
        if role == Qt.ItemDataRole.DisplayRole:
            return tr.title
        return None

    # ---------------------------------------------------------------- data
    def set_tracks(self, tracks: list[Track]):
        self.all = list(tracks)
        self._refilter()

    def set_hide_versions(self, on: bool):
        self.hide_versions = on
        self._refilter()

    def set_album_filter(self, album_id: str):
        self.album_filter = album_id
        self._refilter()

    def _refilter(self):
        self.beginResetModel()
        rows = self.all
        if self.hide_versions:
            for tr in rows:
                if tr.version:
                    tr.checked = False
            rows = [tr for tr in rows if not tr.version]
        if self.album_filter:
            rows = [tr for tr in rows if tr.album_id == self.album_filter]
        self.rows = rows
        self._index.clear()
        self._thumb_rows.clear()
        for i, tr in enumerate(rows):
            self._index.setdefault(tr.video_id, []).append(i)
            self._thumb_rows.setdefault(tr.thumb, []).append(i)
        self.endResetModel()
        self.selection_changed.emit(self.checked_count())

    def checked_tracks(self) -> list[Track]:
        return [tr for tr in self.rows if tr.checked]

    def checked_count(self) -> int:
        return sum(1 for tr in self.rows if tr.checked)

    def set_all_checked(self, on: bool):
        for tr in self.rows:
            tr.checked = on
        if self.rows:
            self.dataChanged.emit(self.index(0), self.index(len(self.rows) - 1))
        self.selection_changed.emit(self.checked_count())

    def toggle(self, row: int):
        tr = self.rows[row]
        tr.checked = not tr.checked
        idx = self.index(row)
        self.dataChanged.emit(idx, idx)
        self.selection_changed.emit(self.checked_count())

    def refresh_video(self, video_id: str):
        for r in self._index.get(video_id, []):
            idx = self.index(r)
            self.dataChanged.emit(idx, idx)

    def refresh_all(self):
        if self.rows:
            self.dataChanged.emit(self.index(0), self.index(len(self.rows) - 1))

    def _img_loaded(self, url: str):
        for r in self._thumb_rows.get(url, []):
            idx = self.index(r)
            self.dataChanged.emit(idx, idx)


class TrackDelegate(QStyledItemDelegate):
    toggled = Signal(int)
    play = Signal(object)
    download = Signal(object)
    menu = Signal(object, QPoint)

    def __init__(self, view: "TrackListView", ctx):
        super().__init__(view)
        self.view = view
        self.ctx = ctx  # state(video_id), file_state(track), playing_id()
        self._font_f = 0.0
        self._fonts()

    def _fonts(self):
        """Shriftlar joriy masshtabda (masshtab o'zgarsa qayta yaratiladi)."""
        if self._font_f == factor():
            return
        self._font_f = factor()
        self.f_title = QFont()
        self.f_title.setPixelSize(px(14))
        self.f_title.setWeight(QFont.Weight.DemiBold)
        self.f_sub = QFont()
        self.f_sub.setPixelSize(px(13))
        self.f_badge = QFont()
        self.f_badge.setPixelSize(px(10))
        self.f_badge.setWeight(QFont.Weight.Bold)

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), row_h())

    @staticmethod
    def regions(rect: QRect) -> dict:
        cy = rect.center().y()
        x = rect.left() + px(12)
        cv = px(48)
        r = {"check": QRect(x, cy - px(10), px(20), px(20)),
             "cover": QRect(x + px(34), rect.top() + (rect.height() - cv) // 2, cv, cv)}
        right = rect.right() - px(8)
        b = px(36)
        r["more"] = QRect(right - b, cy - b // 2, b, b)
        r["dl"] = QRect(right - b * 2 - px(4), cy - b // 2, b, b)
        r["play"] = QRect(right - b * 3 - px(8), cy - b // 2, b, b)
        status_w = px(170) if rect.width() > px(760) else px(120) if rect.width() > px(560) else px(80)
        r["status"] = QRect(r["play"].left() - px(8) - status_w, rect.top(), status_w, rect.height())
        tx = r["cover"].right() + px(16)
        r["text"] = QRect(tx, rect.top() + px(10), max(1, r["status"].left() - tx - px(12)),
                          rect.height() - px(20))
        return r

    def paint(self, p: QPainter, option, index):
        tr: Track = index.data(TrackRole)
        self._fonts()
        rect = option.rect
        rg = self.regions(rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        playing = self.ctx.playing_id() == tr.video_id
        if hover or tr.checked or playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("sel") if not hover else qc("hover"))
            p.drawRoundedRect(QRectF(rect).adjusted(2, 1, -2, -1), 8, 8)

        # checkbox
        cb = QRectF(rg["check"]).adjusted(1, 1, -1, -1)
        if tr.checked:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("accent"))
            p.drawRoundedRect(cb, 4, 4)
            p.drawPixmap(cb.toRect(), icons.pixmap("check", "#ffffff", 18))
        else:
            p.setPen(QPen(qc("text2"), 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(cb.adjusted(1, 1, -1, -1), 4, 4)

        # muqova
        pm = ImageLoader.instance().get(tr.thumb)
        draw_image(p, QRectF(rg["cover"]), pm, 4)
        if playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(QRectF(rg["cover"]), 4, 4)
            q = rg["cover"].width() // 4
            p.drawPixmap(rg["cover"].adjusted(q, q, -q, -q), icons.pixmap("play", "#ffffff", px(24)))

        # badgelar
        badges = []
        if tr.version:
            badges.append(tr.version)
        if tr.is_video:
            badges.append(t("badge_video"))
        badges += getattr(tr, "badges", [])
        fm_b = QFontMetrics(self.f_badge)
        badges_w = sum(fm_b.horizontalAdvance(b) + px(14) for b in badges)

        tx = rg["text"]
        fm_t = QFontMetrics(self.f_title)
        if tx.width() - badges_w < px(60):
            badges, badges_w = [], 0           # tor joy: nom muhimroq
        title = fm_t.elidedText(tr.title, Qt.TextElideMode.ElideRight, max(px(20), tx.width() - badges_w))
        p.setFont(self.f_title)
        p.setPen(QColor(C["accent"] if playing else C["text"]))
        title_rect = QRect(tx.left(), tx.top(), tx.width(), px(22))
        p.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        bx = tx.left() + fm_t.horizontalAdvance(title) + px(8)
        p.setFont(self.f_badge)
        for b in badges:
            w = fm_b.horizontalAdvance(b) + px(10)
            br = QRectF(bx, tx.top() + px(3), w, px(16))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("badge"))
            p.drawRoundedRect(br, 3, 3)
            p.setPen(qc("text2"))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, b)
            bx += w + px(4)

        parts = [tr.artist_text]
        if tr.views:
            v = tr.views
            parts.append(v if any(ch.isalpha() and ch not in "KMBkmb" for ch in v) else f"{v} {t('views')}")
        if tr.album and tr.album.lower() != tr.title.lower():
            parts.append(tr.album)
        sub = " • ".join(x for x in parts if x)
        p.setFont(self.f_sub)
        p.setPen(qc("text2"))
        fm_s = QFontMetrics(self.f_sub)
        p.drawText(QRect(tx.left(), tx.top() + px(23), tx.width(), px(20)),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   fm_s.elidedText(sub, Qt.TextElideMode.ElideRight, tx.width()))

        # holat
        st = self.ctx.state(tr.video_id)
        sr = rg["status"]
        text, col, prog = "", C["text2"], None
        have = self.ctx.file_state(tr)
        if have == "missing" and (not st or st[0] in (ST_DONE, ST_SKIP)):
            text = t("file_missing")
            if fm_s.horizontalAdvance(text) > sr.width():
                text = t("file_missing_short")
        elif st:
            status, progress, msg = st
            if status == ST_RUN:
                text, col, prog = f"{t('st_run')} {int(progress * 100)}%", C["text"], progress
            elif status == ST_WAIT:
                text = t("st_wait")
            elif status == ST_DONE:
                text, col = "✓ " + t("st_done"), C["ok"]
            elif status == ST_ERR:
                text, col = "⚠ " + t("st_error"), C["err"]
            elif status == ST_SKIP:
                text = msg or t("st_skip")
            elif status == ST_CANCEL:
                text = t("st_cancel")
        if not text and have == "ok":
            text, col = t("downloaded_mark"), C["ok"]
        if not text and tr.duration:
            text = tr.duration
        if text:
            p.setFont(self.f_sub)
            p.setPen(QColor(col))
            p.drawText(sr.adjusted(0, 0, 0, -px(8) if prog is not None else 0),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fm_s.elidedText(text, Qt.TextElideMode.ElideRight, sr.width()))
        if prog is not None:
            bw = min(px(110), sr.width())
            bar = QRectF(sr.right() - bw, sr.center().y() + px(10), bw, px(4))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("chip_hover"))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(qc("accent"))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.02, prog), px(4)), 2, 2)

        # tugmalar
        mp = self.view.viewport().mapFromGlobal(QCursor.pos()) if hover else QPoint(-1, -1)
        for key, name in (("play", "play"), ("dl", "download"), ("more", "more")):
            r = rg[key]
            if r.contains(mp):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qc("chip_hover"))
                p.drawEllipse(QRectF(r))
            colr = C["text"] if (hover or key == "more") else C["text3"]
            m = r.width() * 2 // 9
            p.drawPixmap(r.adjusted(m, m, -m, -m), icons.pixmap(name, colr, px(20)))
        p.restore()

    def editorEvent(self, event, model, option, index):
        et = event.type()
        if et not in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick,
                      QEvent.Type.MouseButtonPress):
            return False
        if event.button() not in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
            return False
        tr: Track = index.data(TrackRole)
        rg = self.regions(option.rect)
        pos = event.position().toPoint()
        if et == QEvent.Type.MouseButtonPress:
            return True
        if event.button() == Qt.MouseButton.RightButton:
            if et == QEvent.Type.MouseButtonRelease:
                self.menu.emit(tr, self.view.viewport().mapToGlobal(pos))
            return True
        if et == QEvent.Type.MouseButtonDblClick:
            if not any(rg[k].contains(pos) for k in ("check", "play", "dl", "more")):
                self.play.emit(tr)
            return True
        if rg["play"].contains(pos):
            self.play.emit(tr)
        elif rg["dl"].contains(pos):
            self.download.emit(tr)
        elif rg["more"].contains(pos):
            self.menu.emit(tr, self.view.viewport().mapToGlobal(rg["more"].bottomLeft()))
        else:
            self.toggled.emit(index.row())
        return True

    def helpEvent(self, event, view, option, index):
        tr: Track = index.data(TrackRole)
        if tr is None:
            return False
        rg = self.regions(option.rect)
        pos = event.pos()
        tip = ""
        st = self.ctx.state(tr.video_id)
        if rg["status"].contains(pos) and self.ctx.file_state(tr) == "missing" and (
                not st or st[0] in (ST_DONE, ST_SKIP)):
            tip = t("file_missing")
        elif rg["status"].contains(pos) and st and st[2]:
            tip = st[2]
        elif rg["play"].contains(pos):
            tip = t("m_play")
        elif rg["dl"].contains(pos):
            tip = t("m_download")
        elif rg["text"].contains(pos):
            tip = f"{tr.title}\n{tr.artist_text}" + (f"\n{tr.album}" if tr.album else "")
        if tip:
            QToolTip.showText(event.globalPos(), tip, view)
            return True
        return False


class TrackListView(QListView):
    """Qo'shiqlar ro'yxati o'z ichida aylanadi (sahifa aylanmaydi: moslashuvchan oyna)."""

    MIN_ROWS = 1.5

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setUniformItemSizes(True)
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.apply_scale()

    def apply_scale(self):
        self.setMinimumHeight(int(row_h() * self.MIN_ROWS))
        self.verticalScrollBar().setSingleStep(max(8, row_h() // 2))
        if self.model() is not None:
            self.doItemsLayout()       # bir xil qator balandligi keshlangan - qayta hisoblansin
        self.viewport().update()

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        idx = self.indexAt(e.position().toPoint())
        if idx.isValid():
            self.viewport().update(self.visualRect(idx))

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.viewport().update()


class TrackPanel(QWidget):
    """Ro'yxat + yuqori panel (hammasini belgilash, belgini olib tashlash, remix/live filtri)."""

    play_requested = Signal(object, list)
    download_requested = Signal(list, object)    # tracks, force(None=sozlamadan)
    artist_requested = Signal(str, str)
    selection_changed = Signal(int)

    def __init__(self, ctx, settings, parent=None, show_filter: bool = True):
        super().__init__(parent)
        self.ctx = ctx
        self.model = TrackModel(self)
        self.view = TrackListView(self)
        self.delegate = TrackDelegate(self.view, ctx)
        self.view.setItemDelegate(self.delegate)
        self.view.setModel(self.model)

        self.btn_all = button(t("select_all"), icon_name="check")
        self.btn_none = button(t("select_none"))
        self.cb_hide = QCheckBox(t("hide_versions"))
        self.cb_hide.setChecked(bool(settings.get("hide_versions_default")))
        self.cb_hide.setVisible(show_filter)
        self.model.hide_versions = self.cb_hide.isChecked()
        self.info = label("", "Muted")
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        for w in (self.btn_all, self.btn_none):
            top.addWidget(w)
        top.addSpacing(12)
        top.addWidget(self.cb_hide)
        top.addStretch(1)
        top.addWidget(self.info)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addLayout(top)
        lay.addWidget(self.view, 1)

        self.btn_all.clicked.connect(lambda: self.model.set_all_checked(True))
        self.btn_none.clicked.connect(lambda: self.model.set_all_checked(False))
        self.cb_hide.toggled.connect(self.model.set_hide_versions)
        self.model.selection_changed.connect(self.selection_changed)
        self.model.modelReset.connect(self._update_info)
        self.delegate.toggled.connect(self.model.toggle)
        self.delegate.play.connect(lambda tr: self.play_requested.emit(tr, list(self.model.rows)))
        self.delegate.download.connect(lambda tr: self.download_requested.emit([tr], None))
        self.delegate.menu.connect(self._menu)

    def set_tracks(self, tracks: list[Track]):
        self.model.set_tracks(tracks)

    def apply_scale(self):
        self.view.apply_scale()
        self.layout().setSpacing(px(10))

    def _update_info(self):
        n_all, n = len(self.model.all), len(self.model.rows)
        txt = t("songs_count", n=n)
        if n != n_all:
            txt += f" / {n_all}"
        self.info.setText(txt)

    def _menu(self, tr: Track, pos: QPoint):
        m = QMenu(self)
        m.addAction(icons.icon("download", C["text"], 18), t("m_download"),
                    lambda: self.download_requested.emit([tr], None))
        m.addAction(t("m_force"), lambda: self.download_requested.emit([tr], True))
        m.addAction(icons.icon("play", C["text"], 18), t("m_play"),
                    lambda: self.play_requested.emit(tr, list(self.model.rows)))
        m.addSeparator()
        m.addAction(icons.icon("check", C["text"], 18), t("m_select"), lambda: self._toggle_track(tr))
        if tr.artist_ids and tr.artist_ids[0]:
            m.addAction(t("m_artist"), lambda: self.artist_requested.emit(tr.artist_ids[0], tr.main_artist))
        m.addAction(t("m_open_yt" if getattr(tr, "extractor", "youtube") == "youtube" else "m_open_site"),
                    lambda: _open_url(getattr(tr, "url", "") or f"https://music.youtube.com/watch?v={tr.video_id}"))
        m.addAction(t("m_copy"), lambda: QGuiApplication.clipboard().setText(f"{tr.artist_text} - {tr.title}"))
        m.exec(pos)

    def _toggle_track(self, tr):
        rows = self.model._index.get(tr.video_id, [])
        if rows:
            self.model.toggle(rows[0])


def _open_url(url: str):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl(url))


class ActionBar(QFrame):
    """Sahifa pastidagi doimiy panel: hisoblagich, ZIP/raqam/majburan, yuklash tugmalari."""

    download = Signal(list, bool, bool, bool)  # tracks, zip, numbering, force

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setObjectName("ActionBar")
        self.panel: TrackPanel | None = None
        self.count = label(t("selected_n", n=0), "H3")
        self.cb_zip = QCheckBox(t("make_zip"))
        self.cb_zip.setChecked(bool(settings.get("zip_default")))
        self.cb_num = QCheckBox(t("numbering"))
        self.cb_num.setChecked(bool(settings.get("numbering_default")))
        self.cb_force = QCheckBox(t("force"))
        self.btn_sel = button(t("dl_selected"), "Primary", "download")
        self.btn_all = button(t("dl_all"), None, "download")
        self.opts = QWidget()
        ol = QHBoxLayout(self.opts)
        ol.setContentsMargins(0, 0, 0, 0)
        ol.setSpacing(16)
        for w in (self.cb_zip, self.cb_num, self.cb_force):
            ol.addWidget(w)
        self.row1 = QHBoxLayout()
        self.row1.setSpacing(16)
        self.row1.addWidget(self.count)
        self.row1.addStretch(1)
        self.row1.addWidget(self.opts)
        self.row1.addSpacing(8)
        self.row1.addWidget(self.btn_all)
        self.row1.addWidget(self.btn_sel)
        self.row2 = QHBoxLayout()
        self.row2.setContentsMargins(0, 0, 0, 0)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 10, 24, 10)
        lay.setSpacing(8)
        lay.addLayout(self.row1)
        lay.addLayout(self.row2)
        self._two_rows = False
        self.btn_sel.clicked.connect(self._sel)
        self.btn_all.clicked.connect(self._all)
        self.set_count(0)

    def apply_scale(self):
        self.layout().setContentsMargins(px(24), px(10), px(24), px(10))
        self.layout().setSpacing(px(8))
        self.row1.setSpacing(px(16))
        self.opts.layout().setSpacing(px(16))
        self._relayout()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _relayout(self):
        need = (self.count.sizeHint().width() + self.opts.sizeHint().width() + self.btn_all.sizeHint().width()
                + self.btn_sel.sizeHint().width() + px(48 + 16 * 4 + 40))
        two = self.width() < need
        if two != self._two_rows:
            self._two_rows = two
            if two:
                self.row1.removeWidget(self.opts)
                self.row2.addWidget(self.opts)
                self.row2.addStretch(1)
            else:
                while self.row2.count():
                    it = self.row2.takeAt(0)
                    if it.widget() is None:
                        del it
                self.row1.insertWidget(2, self.opts)

    def attach(self, panel: TrackPanel):
        self.panel = panel
        panel.selection_changed.connect(self.set_count)
        panel.model.modelReset.connect(lambda: self.set_count(panel.model.checked_count()))
        panel.download_requested.connect(self._single)

    def set_count(self, n: int):
        self.count.setText(t("selected_n", n=n))
        self.btn_sel.setEnabled(n > 0)
        self.btn_all.setEnabled(bool(self.panel and self.panel.model.rows))

    def _sel(self):
        if self.panel:
            self.download.emit(self.panel.model.checked_tracks(), self.cb_zip.isChecked(),
                               self.cb_num.isChecked(), self.cb_force.isChecked())

    def _all(self):
        if self.panel:
            self.download.emit(list(self.panel.model.rows), self.cb_zip.isChecked(),
                               self.cb_num.isChecked(), self.cb_force.isChecked())

    def _single(self, tracks: list, force):
        # bitta qo'shiq: ZIP qilinmaydi, raqam qo'yilmaydi
        self.download.emit(tracks, False, False, bool(force) if force is not None else self.cb_force.isChecked())
