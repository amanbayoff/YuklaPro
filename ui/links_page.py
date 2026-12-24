"""Havoladan yuklash: YouTube/TikTok/Instagram/Pinterest/VK/OK... (yt-dlp qo'llaydigan barcha saytlar)."""
from __future__ import annotations

import datetime

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLayout, QPlainTextEdit, QVBoxLayout

from app import media
from app.errors import friendly, login_site, needs_login
from app.i18n import t

from .async_util import run_async
from .format_picker import FormatPicker
from .pages import ScrollPage
from .track_list import ActionBar, TrackPanel
from .scale import px
from .widgets import ElideLabel, button, label


class FlowLayout(QLayout):
    """Elementlarni qatorga sig'guncha joylab, keyingi qatorga o'tkazadi."""

    def __init__(self, parent=None, spacing=8, single_line: bool = False):
        super().__init__(parent)
        self._items = []
        self._sp = spacing
        self.single_line = single_line     # sig'maganlari ko'rsatilmaydi (sahifa balandligi o'zgarmasin)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._do(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        if self.single_line:
            s.setWidth(0)
        return s

    def set_spacing(self, sp: int):
        self._sp = sp
        self.invalidate()

    def _do(self, rect, test):
        x, y, line_h = rect.x(), rect.y(), 0
        hidden = False
        for it in self._items:
            hint = it.sizeHint()
            nx = x + hint.width() + self._sp
            if self.single_line and (hidden or nx - self._sp > rect.right()):
                hidden = True              # bir qatorga sig'maydi - yashiriladi (0 o'lcham)
                if not test:
                    it.setGeometry(QRect(rect.x(), rect.y(), 0, 0))
                continue
            if nx - self._sp > rect.right() and line_h > 0:
                x, y = rect.x(), y + line_h + self._sp
                nx = x + hint.width() + self._sp
                line_h = 0
            if not test:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


class MediaActionBar(ActionBar):
    """ActionBar + format tanlash (video sifati / audio formati)."""

    def __init__(self, settings, parent=None):
        super().__init__(settings, parent)
        self.picker = FormatPicker(settings, compact=True)
        self.opts.layout().insertWidget(0, self.picker)
        self.cb_force.hide()


class LinksPage(ScrollPage):
    INPUT_H = 72

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, with_actions=False, parent=parent)
        self._set_actions(MediaActionBar(ctx.settings))
        self._req = 0
        self._pending = 0
        self._total = 0
        self._errors: list[str] = []
        self.items: list = []

        head = QVBoxLayout()
        head.setSpacing(1)
        head.addWidget(label(t("links_title"), "H1"))
        self.sub = ElideLabel(t("links_sub"), "Small")
        head.addWidget(self.sub)
        self.lay.addLayout(head)
        card = QFrame()
        card.setObjectName("Card")
        self.card_lay = QVBoxLayout(card)
        flow = FlowLayout(spacing=6, single_line=True)
        self.flow = flow
        for name in media.PLATFORMS + ["…"]:
            flow.addWidget(label(name, "Pill"))
        self.card_lay.addLayout(flow)

        self.input = QPlainTextEdit()
        self.input.setPlaceholderText(t("links_ph"))
        self.btn_paste = button(t("paste"))
        self.btn_analyze = button(t("analyze"), "Primary", "search")
        self.btn_clear = button(t("clear"))
        self.card_lay.addWidget(self.input)
        row = QHBoxLayout()
        row.setSpacing(8)
        for b in (self.btn_analyze, self.btn_paste, self.btn_clear):
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        row.addSpacing(4)
        row.addLayout(self.status_row(), 1)
        sp = self.status.sizePolicy()
        sp.setRetainSizeWhenHidden(True)             # holat matni yo'q paytda tugmalar cho'zilib ketmasin
        self.status.setSizePolicy(sp)
        self.card_lay.addLayout(row)
        self.lay.addWidget(card)
        self.status.hide()

        self.panel = TrackPanel(ctx, ctx.settings, show_filter=False)
        self.panel.play_requested.connect(ctx.play)
        self.actions.attach(self.panel)
        self.lay.addWidget(self.panel, 1)

        self.btn_paste.clicked.connect(self._paste)

        self.btn_analyze.clicked.connect(self.analyze)
        self.btn_clear.clicked.connect(self._clear)
        self.btn_retry.clicked.connect(self.analyze)
        self.actions.download.connect(self._download)
        QShortcut(QKeySequence("Ctrl+Return"), self.input, activated=self.analyze)

    def apply_scale(self):
        super().apply_scale()
        self.input.setMinimumHeight(px(54))          # kichik oynada matn maydoni siqiladi, ro'yxatga joy qoladi
        self.input.setMaximumHeight(px(self.INPUT_H))
        self.flow.set_spacing(px(6))
        self.card_lay.setContentsMargins(px(12), px(10), px(12), px(10))
        self.card_lay.setSpacing(px(8))

    def showEvent(self, e):
        super().showEvent(e)
        if not self.input.toPlainText().strip():
            clip = QGuiApplication.clipboard().text() or ""
            if media.find_urls(clip):
                self.input.setPlainText(clip.strip())

    def _paste(self):
        clip = QGuiApplication.clipboard().text() or ""
        cur = self.input.toPlainText().strip()
        self.input.setPlainText((cur + "\n" + clip.strip()).strip() if cur else clip.strip())

    def _clear(self):
        self._req += 1                   # davom etayotgan tahlil natijasi tozalangan ro'yxatga qaytib tushmasin
        self.btn_analyze.setEnabled(True)
        self.input.clear()
        self.sub.show()
        self.items = []
        self.panel.set_tracks([])
        self.hide_status()

    def analyze(self):
        self.sub.hide()          # holat qatoriga joy: 800x550 oynada ro'yxat siqilib qolmasin
        self._req += 1
        urls = media.find_urls(self.input.toPlainText())
        if not urls:
            self.show_error(t("links_no_url"))
            self.btn_retry.hide()
            self.btn_analyze.setEnabled(True)
            return
        req = self._req
        self.items = []
        self.panel.set_tracks([])
        self._errors = []
        self.status.setToolTip("")
        self._total = len(urls)
        self._pending = len(urls)
        self._done_n = 0
        self.btn_analyze.setEnabled(False)
        self.show_loading(t("analyzing", n=0, total=len(urls)))
        self._order = {u: i for i, u in enumerate(urls)}
        self._results: dict[str, list] = {}
        for u in urls:
            run_async(media.analyze, u, priority=-1,       # ko'p havola qidiruv va sahifalarni kuttirmasin
                      on_done=lambda r, q=req, url=u: self._one_done(q, url, r),
                      on_error=lambda e, q=req, url=u: self._one_failed(q, url, e))

    def _one_done(self, req, url, res):
        if req != self._req:
            return
        self._results[url] = res["items"]
        for m in res["items"]:
            m.checked = True       # faqat kelganda: qolgan havolalar kutilayotganda olib tashlangan belgi qaytmasin
        self._step()

    def _one_failed(self, req, url, err):
        if req != self._req:
            return
        self._errors.append(t("links_failed", url=url if len(url) < 70 else url[:67] + "…", e=friendly(err)))
        if needs_login(err) and not login_site(err) and hasattr(self.ctx, "offer_login"):
            self.ctx.offer_login(url)
        self._step()

    def _step(self):
        self._pending -= 1
        done = self._total - self._pending
        seen, items = set(), []
        for u in sorted(self._results, key=lambda x: self._order.get(x, 0)):
            for m in self._results[u]:
                if m.base not in seen:
                    seen.add(m.base)
                    m.album = m.playlist
                    items.append(m)
        self.items = items
        self.panel.set_tracks(items)
        if self._pending > 0:
            self.show_loading(t("analyzing", n=done, total=self._total))
            return
        self.btn_analyze.setEnabled(True)
        if self._errors:
            msg = "\n".join(self._errors[:2])
            if len(self._errors) > 2:                # qolgani maslahatda: kartani cho'zib yubormasin
                msg += f" … +{len(self._errors) - 2}"
            if items:
                msg = t("links_found", n=len(items)) + " · " + msg
            self.show_error(msg)
            self.status.setToolTip("\n".join(self._errors))
        elif items:
            self.show_loading(t("links_found", n=len(items)), busy=False)
        else:
            self.show_loading(t("nothing_found"), busy=False)

    def _download(self, items, zip_, num, force):
        opts = self.actions.picker.options()
        jobs = [media.with_opts(m, opts) for m in items]
        name = media.batch_name_for(jobs, t("links_batch", d=f"{datetime.date.today():%Y-%m-%d}"))
        if len(jobs) == 1 and not jobs[0].playlist:
            name = jobs[0].extractor.capitalize() if jobs[0].extractor else name
        self.ctx.download(jobs, name, zip_, num, force)
