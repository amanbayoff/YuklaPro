"""Havoladan yuklash: YouTube/TikTok/Instagram/Pinterest/VK/OK... (yt-dlp qo'llaydigan barcha saytlar)."""
from __future__ import annotations

import datetime

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QLayout, QPlainTextEdit, QSizePolicy, QVBoxLayout

from app import media
from app.errors import friendly, needs_login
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
    INPUT_H = 96

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, with_actions=False, parent=parent)
        self.actions = MediaActionBar(ctx.settings)
        self.layout().addWidget(self.actions)
        self._req = 0
        self._pending = 0
        self._total = 0
        self._errors: list[str] = []
        self.items: list = []

        self.lay.addWidget(label(t("links_title"), "H1"))
        self.sub = ElideLabel(t("links_sub"), "Muted")
        self.lay.addWidget(self.sub)
        flow = FlowLayout(spacing=8, single_line=True)
        self.flow = flow
        for name in media.PLATFORMS + ["…"]:
            chip = button(name, "Chip")
            chip.setCursor(Qt.CursorShape.ArrowCursor)
            chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            chip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            flow.addWidget(chip)
        self.lay.addLayout(flow)

        self.input = QPlainTextEdit()
        self.input.setPlaceholderText(t("links_ph"))
        self.input.setFixedHeight(96)
        self.input.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_paste = button(t("paste"), None, "copy")
        self.btn_analyze = button(t("analyze"), "Primary", "search")
        self.btn_clear = button(t("clear"))
        col = QVBoxLayout()
        col.setSpacing(8)
        col.addWidget(self.btn_analyze)
        col.addWidget(self.btn_paste)
        col.addWidget(self.btn_clear)
        col.addStretch(1)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.input, 1)
        row.addLayout(col)
        self.lay.addLayout(row)
        self.lay.addLayout(self.status_row())
        self.status.hide()

        self.panel = TrackPanel(ctx, ctx.settings, show_filter=False)
        self.panel.play_requested.connect(ctx.play)
        self.actions.attach(self.panel)
        self.lay.addWidget(self.panel, 1)

        self.in_col = col
        self.btn_paste.clicked.connect(self._paste)

        self.btn_analyze.clicked.connect(self.analyze)
        self.btn_clear.clicked.connect(self._clear)
        self.btn_retry.clicked.connect(self.analyze)
        self.actions.download.connect(self._download)
        QShortcut(QKeySequence("Ctrl+Return"), self.input, activated=self.analyze)

    def apply_scale(self):
        super().apply_scale()
        self.input.setFixedHeight(px(self.INPUT_H))
        self.flow.set_spacing(px(8))
        self.in_col.setSpacing(px(8))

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
        self.input.clear()
        self.sub.show()
        self.items = []
        self.panel.set_tracks([])
        self.hide_status()

    def analyze(self):
        self.sub.hide()          # holat qatoriga joy: 800x550 oynada ro'yxat siqilib qolmasin
        urls = media.find_urls(self.input.toPlainText())
        if not urls:
            self.show_error(t("links_no_url"))
            self.btn_retry.hide()
            return
        self._req += 1
        req = self._req
        self.items = []
        self.panel.set_tracks([])
        self._errors = []
        self._total = len(urls)
        self._pending = len(urls)
        self._done_n = 0
        self.btn_analyze.setEnabled(False)
        self.show_loading(t("analyzing", n=0, total=len(urls)))
        self._order = {u: i for i, u in enumerate(urls)}
        self._results: dict[str, list] = {}
        for u in urls:
            run_async(media.analyze, u,
                      on_done=lambda r, q=req, url=u: self._one_done(q, url, r),
                      on_error=lambda e, q=req, url=u: self._one_failed(q, url, e))

    def _one_done(self, req, url, res):
        if req != self._req:
            return
        self._results[url] = res["items"]
        self._step()

    def _one_failed(self, req, url, err):
        if req != self._req:
            return
        self._errors.append(t("links_failed", url=url if len(url) < 70 else url[:67] + "…", e=friendly(err)))
        if needs_login(err) and hasattr(self.ctx, "offer_login"):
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
                    m.checked = True
                    items.append(m)
        self.items = items
        self.panel.set_tracks(items)
        if self._pending > 0:
            self.show_loading(t("analyzing", n=done, total=self._total))
            return
        self.btn_analyze.setEnabled(True)
        if self._errors:
            msg = "\n".join(self._errors)
            if items:
                msg = t("links_found", n=len(items)) + "\n" + msg
            self.show_error(msg)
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
