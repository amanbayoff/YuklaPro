"""Qo'shiqlar ro'yxati: model + delegate (tez chiziladi, yuzlab qatorda ham qotmaydi)."""
from __future__ import annotations

import re

from PySide6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QPoint, QRect, QRectF, QSize, Qt,
                            Signal)
from PySide6.QtGui import QColor, QCursor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QFrame, QHBoxLayout, QListView,
                               QStyle, QStyledItemDelegate, QToolTip, QVBoxLayout, QWidget)

from app.i18n import t
from app.models import (ST_CANCEL, ST_DONE, ST_ERR, ST_NET, ST_PAUSE, ST_RUN, ST_SKIP, ST_WAIT, Track)

from . import icons
from .images import ImageLoader
from .theme import C, fpx, qc
from .scale import factor, px
from .widgets import button, draw_image, label, menu


ROW_H = 56            # asosiy (1.0 masshtabdagi) qator balandligi; haqiqiysi - row_h()
TrackRole = Qt.ItemDataRole.UserRole + 1
# holat -> (belgi, matn kaliti, rang)
ST_LOOK = {ST_WAIT: ("", "st_wait", "text2"), ST_DONE: ("✓ ", "st_done", "ok"), ST_ERR: ("⚠ ", "st_error", "err"),
           ST_CANCEL: ("", "st_cancel", "text2"), ST_PAUSE: ("", "st_pause", "text2"),
           ST_NET: ("", "st_net", "warn")}


def row_h() -> int:
    return px(ROW_H)


def row_title(tr) -> str:
    """Nom qatori: "Ijrochi - Qo'shiq" ko'rinishidagi nomdan ijrochi olib tashlanadi (u pastki qatorda turibdi)."""
    for name in (tr.artist_text, tr.main_artist):
        if name and tr.title[:len(name)].casefold() == name.casefold():
            rest = tr.title[len(name):].lstrip()
            if rest[:1] in ("-", "–", "—") and rest[1:].strip():
                return rest[1:].strip()
    return tr.title


class TrackModel(QAbstractListModel):
    selection_changed = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.all: list[Track] = []
        self.rows: list[Track] = []
        self.hide_versions = False
        self.album_filter: str = ""
        self.album_tracks: list[Track] = []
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

    def set_album_filter(self, album_id: str, tracks: list[Track] = ()):
        self.album_filter, self.album_tracks = album_id, list(tracks)
        self._refilter()

    def _refilter(self):
        self.beginResetModel()
        rows = self.album_tracks if self.album_filter else self.all
        if self.hide_versions:
            for tr in rows:
                if tr.version:
                    tr.checked = False
            rows = [tr for tr in rows if not tr.version]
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


def views_text(v: str) -> str:
    """YouTube Music inglizcha "470M plays" yoki yalang'och "1.2M" beradi -> joriy tilda."""
    m = re.fullmatch(r"([\d.,]+(?:\s*[KMB])?)\s*(plays?|views?)?", v.strip(), re.I)
    return f"{m[1]} {t('views')}" if m else v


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
        self.btn_text = {"play": t("m_play"), "dl": t("m_download")}

    def _fonts(self):
        """Shrift va tugma o'lchamlari joriy masshtabda (masshtab o'zgarsa qayta hisoblanadi)."""
        if self._font_f == factor():
            return
        self._font_f = factor()

        def font(n, weight=QFont.Weight.Normal):
            f = QFont(self.view.font())
            f.setPixelSize(fpx(n))
            f.setWeight(weight)
            return f
        self.f_title = font(13.5, QFont.Weight.DemiBold)
        self.f_sub = font(12)
        self.f_badge = font(10, QFont.Weight.Bold)
        self.f_btn = font(12, QFont.Weight.DemiBold)
        self.fm_title, self.fm_sub = QFontMetrics(self.f_title), QFontMetrics(self.f_sub)
        self.fm_badge = QFontMetrics(self.f_badge)
        fm = QFontMetrics(self.f_btn)
        self.btn_w = {k: fm.horizontalAdvance(txt) + px(36) for k, txt in self.btn_text.items()}

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), row_h())

    def regions(self, rect: QRect) -> dict:
        """Qator qismlari. Keng qatorda "Tinglash" va "Yuklash" yozuvli, tor qatorda - faqat belgi."""
        self._fonts()
        cy = rect.center().y() + 1
        x = rect.left() + px(12)
        cv, ck, b = px(40), px(18), px(30)
        r = {"check": QRect(x, cy - ck // 2, ck, ck),
             "cover": QRect(x + ck + px(11), rect.top() + (rect.height() - cv) // 2, cv, cv)}
        wide = rect.width() > px(780)
        right = rect.right() - px(8)
        for key in ("more", "dl", "play"):
            w = self.btn_w[key] if wide and key in self.btn_w else b
            r[key] = QRect(right - w, cy - b // 2, w, b)
            right -= w + px(6)
        status_w = px(170) if rect.width() > px(900) else px(130) if rect.width() > px(600) else px(90)
        r["status"] = QRect(right - px(6) - status_w, rect.top(), status_w, rect.height())
        tx = r["cover"].right() + px(12)
        r["text"] = QRect(tx, rect.top(), max(1, r["status"].left() - tx - px(10)), rect.height())
        return r

    def _status(self, tr, st, have, width: int) -> tuple[str, str, float | None]:
        """Holat ustuni: (matn, rang kaliti, progress yoki None)."""
        if have == "missing" and (not st or st[0] in (ST_DONE, ST_SKIP)):
            text = t("file_missing")
            return (text if self.fm_sub.horizontalAdvance(text) <= width else t("file_missing_short")), "warn", None
        if st:
            status, progress, msg = st
            if status == ST_RUN:
                text = f"{t('st_run')} {int(progress * 100)}%"
                if self.fm_sub.horizontalAdvance(text) > width:
                    text = f"{int(progress * 100)}%"
                return text, "text", progress
            if status in ST_LOOK:
                pre, key, col = ST_LOOK[status]
                return pre + t(key), col, None
            if status == ST_SKIP:
                return msg or t("st_skip"), "text2", None
        if have == "ok":
            return t("downloaded_mark"), "ok", None
        return tr.duration or "", "text2", None

    def paint(self, p: QPainter, option, index):
        tr: Track = index.data(TrackRole)
        rect = option.rect
        rg = self.regions(rect)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        playing = self.ctx.playing_id() == tr.video_id
        left_text = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

        # fon va qatorlar orasidagi chiziq
        p.setPen(Qt.PenStyle.NoPen)
        if index.row():
            p.fillRect(QRect(rect.left() + px(10), rect.top(), rect.width() - px(20), 1), qc("border"))
        if hover or tr.checked or playing:
            p.setBrush(qc("accent_soft" if tr.checked else "surface2"))
            p.drawRoundedRect(QRectF(rect).adjusted(2, 2, -2, -1), px(8), px(8))
        if playing:
            p.setBrush(qc("accent"))
            p.drawRoundedRect(QRectF(rect.left() + 2, rect.top() + px(12), px(3), rect.height() - px(24)), 1.5, 1.5)

        # belgilash katagi
        cb = QRectF(rg["check"]).adjusted(1, 1, -1, -1)
        if tr.checked:
            p.setBrush(qc("accent"))
            p.drawRoundedRect(cb, px(4), px(4))
            p.drawPixmap(cb.toRect(), icons.pixmap("check", C["accent_fg"], 18))
        else:
            p.setPen(QPen(qc("text3"), 1.3))
            p.setBrush(qc("surface"))
            p.drawRoundedRect(cb.adjusted(0.5, 0.5, -0.5, -0.5), px(4), px(4))

        # muqova
        cover = QRectF(rg["cover"])
        draw_image(p, cover, ImageLoader.instance().get(tr.thumb), px(7))
        if playing:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 120))
            p.drawRoundedRect(cover, px(7), px(7))
            q = rg["cover"].width() // 4
            p.drawPixmap(rg["cover"].adjusted(q, q, -q, -q), icons.pixmap("play", "#ffffff", px(24)))

        # nom + belgilar (REMIX, KLIP...)
        badges = [b for b in (tr.version, t("badge_video") if tr.is_video else "", *getattr(tr, "badges", [])) if b]
        fm_t, fm_s, fm_b = self.fm_title, self.fm_sub, self.fm_badge
        badges_w = sum(fm_b.horizontalAdvance(b) + px(14) for b in badges)
        tx = rg["text"]
        if tx.width() - badges_w < px(60):
            badges, badges_w = [], 0           # tor joy: nom muhimroq
        h1, h2 = fm_t.height(), fm_s.height()
        top = tx.top() + (tx.height() - h1 - h2 - px(2)) // 2
        title = fm_t.elidedText(row_title(tr), Qt.TextElideMode.ElideRight, max(px(20), tx.width() - badges_w))
        p.setFont(self.f_title)
        p.setPen(qc("accent" if playing else "text"))
        p.drawText(QRect(tx.left(), top, tx.width(), h1), left_text, title)
        bx = tx.left() + fm_t.horizontalAdvance(title) + px(8)
        p.setFont(self.f_badge)
        bh = fm_b.height() + px(2)
        for b in badges:
            br = QRectF(bx, top + (h1 - bh) / 2, fm_b.horizontalAdvance(b) + px(10), bh)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("surface3"))
            p.drawRoundedRect(br, px(4), px(4))
            p.setPen(qc("text2"))
            p.drawText(br, Qt.AlignmentFlag.AlignCenter, b)
            bx += br.width() + px(4)

        parts = [tr.artist_text]
        if tr.views:
            parts.append(views_text(tr.views))
        if tr.album and tr.album.lower() != tr.title.lower():
            parts.append(tr.album)
        p.setFont(self.f_sub)
        p.setPen(qc("text2"))
        p.drawText(QRect(tx.left(), top + h1 + px(2), tx.width(), h2), left_text,
                   fm_s.elidedText(" • ".join(x for x in parts if x), Qt.TextElideMode.ElideRight, tx.width()))

        # holat
        sr = rg["status"]
        text, col, prog = self._status(tr, self.ctx.state(tr.video_id), self.ctx.file_state(tr), sr.width())
        if text:
            p.setPen(qc(col))
            p.drawText(sr.adjusted(0, 0, 0, -px(8) if prog is not None else 0),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fm_s.elidedText(text, Qt.TextElideMode.ElideRight, sr.width()))
        if prog is not None:
            bw = min(px(120), sr.width())
            bar = QRectF(sr.right() - bw, sr.center().y() + px(9), bw, px(4))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qc("press"))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(qc("accent"))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * max(0.03, prog), bar.height()), 2, 2)

        # tugmalar
        mp = self.view.viewport().mapFromGlobal(QCursor.pos()) if hover else QPoint(-1, -1)
        down = bool(QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton)
        p.setFont(self.f_btn)
        n = px(16)
        for key, name in (("play", "play"), ("dl", "download"), ("more", "more")):
            r = rg[key]
            over = r.contains(mp)
            fg = C["accent" if key == "play" else "text"]
            if key == "more":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qc("press" if down else "surface3") if over else Qt.BrushStyle.NoBrush)
            else:
                p.setPen(QPen(qc("text3" if over else "border"), 1))
                p.setBrush(qc("press" if down else "surface3") if over else qc("surface"))
            p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), px(8), px(8))
            wide = r.width() > r.height()
            ix = r.left() + px(9) if wide else r.left() + (r.width() - n) // 2
            p.drawPixmap(QRect(ix, r.top() + (r.height() - n) // 2, n, n), icons.pixmap(name, fg, n))
            if wide:
                p.setPen(QColor(fg))
                p.drawText(r.adjusted(px(9) + n + px(4), 0, 0, 0), left_text, self.btn_text[key])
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
        self.setObjectName("Tracks")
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

    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        self.viewport().update()        # bosilgan tugma ko'rinishi

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.viewport().update()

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
        self.count_key = "songs_count" if show_filter else "files_count"     # "Havoladan yuklash": video, rasm ham
        self.model = TrackModel(self)
        self.view = TrackListView(self)
        self.delegate = TrackDelegate(self.view, ctx)
        self.view.setItemDelegate(self.delegate)
        self.view.setModel(self.model)

        self.btn_all = button(t("select_all"), "Compact")
        self.btn_none = button(t("select_none"), "Compact")
        self.cb_hide = QCheckBox(t("hide_versions"))
        # filtr ko'rinmaydigan sahifada ("Havoladan yuklash") remixlar bildirmay yashirinib qolmasin
        self.cb_hide.setChecked(show_filter and bool(settings.get("hide_versions_default")))
        self.cb_hide.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.cb_hide.setVisible(show_filter)
        self.model.hide_versions = self.cb_hide.isChecked()
        self.info = label("", "Small")
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        for w in (self.btn_all, self.btn_none):
            top.addWidget(w)
        top.addSpacing(4)
        top.addWidget(self.cb_hide)
        top.addStretch(1)
        top.addWidget(self.info)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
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
        self.layout().setSpacing(px(8))

    def _update_info(self):
        n_all, n = len(self.model.all), len(self.model.rows)
        txt = t(self.count_key, n=n)
        if n != n_all:
            txt += f" / {n_all}"
        self.info.setText(txt)

    def _menu(self, tr: Track, pos: QPoint):
        m = menu(self)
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
        m.deleteLater()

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
        for cb in (self.cb_zip, self.cb_num, self.cb_force):
            cb.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.btn_sel = button(t("dl_selected"), "Primary")
        self.btn_all = button(t("dl_all"))
        self.opts = QWidget()
        ol = QHBoxLayout(self.opts)
        ol.setContentsMargins(0, 0, 0, 0)
        for w in (self.cb_zip, self.cb_num, self.cb_force):
            ol.addWidget(w)
        self.row1 = QHBoxLayout()
        self.row1.addWidget(self.count)
        self.row1.addWidget(self.opts)
        self.row1.addStretch(1)
        self.row1.addWidget(self.btn_all)
        self.row1.addWidget(self.btn_sel)
        self.row2 = QHBoxLayout()
        self.row2.setContentsMargins(0, 0, 0, 0)
        lay = QVBoxLayout(self)
        lay.addLayout(self.row1)
        lay.addLayout(self.row2)
        self._two_rows = False
        self.btn_sel.clicked.connect(self._sel)
        self.btn_all.clicked.connect(self._all)
        self.set_count(0)

    def apply_scale(self):
        self.layout().setContentsMargins(px(12), px(7), px(8), px(7))
        self.layout().setSpacing(px(5))
        self.row1.setSpacing(px(12))
        self.opts.layout().setSpacing(px(12))
        self._relayout()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._relayout()

    def _relayout(self):
        need = (self.count.sizeHint().width() + self.opts.sizeHint().width() + self.btn_all.sizeHint().width()
                + self.btn_sel.sizeHint().width() + px(20 + 12 * 4) + 2)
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
                self.row1.insertWidget(1, self.opts)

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
