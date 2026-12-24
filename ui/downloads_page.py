"""Yuklashlar sahifasi: navbat (partiyalar), progress, xatolar, tarix."""
from __future__ import annotations

import datetime
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QProgressBar, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from app.errors import friendly
from app.i18n import t
from app.rate import fmt_eta, fmt_size, fmt_speed
from app.models import ST_CANCEL, ST_DONE, ST_ERR, ST_FINAL, ST_NET, ST_PAUSE, ST_PENDING, ST_RUN, ST_SKIP, ST_WAIT

from .pages import ScrollPage
from .theme import C
from .scale import px, set_icon
from .track_list import row_title
from .widgets import CurrentStack, ElideLabel, ask, button, label, refresh_icon, set_state

_ST_KEY = {ST_WAIT: "st_wait", ST_RUN: "st_run", ST_DONE: "st_done", ST_ERR: "st_error",
           ST_SKIP: "st_skip", ST_CANCEL: "st_cancel", ST_PAUSE: "st_pause", ST_NET: "st_net"}


SORTS = ("new", "old", "big", "small", "name")


def item_bytes(it) -> int:
    """Element hajmi (bayt): tayyor bo'lsa fayl hajmi, yuklanayotgan bo'lsa ma'lum umumiy hajm; noma'lum - 0."""
    return int(getattr(it, "size", 0) or it.meter.total or 0)


def item_detail(it) -> str:
    """Element qatori uchun: "12.3 / 27.5 MB · 2.4 MB/s · 0:07 qoldi" yoki tayyorida faqat hajm."""
    m = it.meter
    parts = []
    if it.status == ST_RUN:
        if m.total:
            parts.append(f"{fmt_size(m.done)} / {fmt_size(m.total)}")
        if m.speed > 0:
            parts.append(fmt_speed(m.speed))
        if m.eta >= 0:
            parts.append(fmt_eta(m.eta))
    elif it.status == ST_DONE and item_bytes(it):
        parts.append(fmt_size(item_bytes(it)))
    return " · ".join(parts)


def batch_rate(b) -> dict:
    """Partiya bo'yicha: umumiy tezlik, yuklangan/umumiy hajm va qolgan vaqt.
    Hajmi hali noma'lum (navbatdagi) elementlar ma'lum hajmlarning o'rtachasi bilan taxmin qilinadi."""
    speed = sum(it.meter.speed for it in b.items if it.status == ST_RUN)
    known, done, unknown = [], 0, 0
    for it in b.items:
        if it.status in (ST_ERR, ST_CANCEL, ST_SKIP):
            continue
        n = item_bytes(it)
        if n:
            known.append(n)
            done += n if it.status == ST_DONE else min(n, it.meter.done if it.status == ST_RUN else 0)
        elif it.status != ST_DONE:
            unknown += 1
    total = sum(known)
    estimated = bool(unknown and known)
    if estimated:
        total += unknown * total / len(known)
    eta = (total - done) / speed if speed > 0 and total > done else -1
    return {"speed": speed, "done": done, "total": int(total), "eta": eta, "estimated": estimated}


def open_folder(path: str):
    if not path:
        return
    target = path if os.path.isdir(path) else os.path.dirname(path)
    if os.name == "nt" and os.path.isfile(path):
        import subprocess
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"')
        return
    QDesktopServices.openUrl(QUrl.fromLocalFile(target))


class BatchCard(QFrame):
    def __init__(self, batch, manager, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.batch = batch
        self.manager = manager
        self.title = ElideLabel(batch.name, "H3")
        self.state = label("", "Tag")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.stats = label("", "Small", wrap=True)  # ZIP yo'li uzun bo'lishi mumkin: kartani kengaytirmasin
        self.btn_cancel = button(t("cancel"), "Compact")
        self.btn_retry = button(t("retry_failed"), "Compact")
        self.btn_open = button(t("open_folder"), "Compact")
        self.errors = label("", "Small", wrap=True)
        set_state(self.errors, "state", "err")
        self.errors.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.tree = QTreeWidget()
        self.tree.setObjectName("DlTree")
        self.tree.setColumnCount(4)
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.tree.setUniformRowHeights(True)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setMinimumSectionSize(1)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.items: dict[str, QTreeWidgetItem] = {}
        self.toggles: dict[str, object] = {}   # video_id -> ⏸/▶ tugmasi
        for i, it in enumerate(batch.items, 1):
            row = QTreeWidgetItem([str(i), f"{it.track.artist_text} - {row_title(it.track)}", "", ""])
            row.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.items[it.track.video_id] = row
            self.tree.addTopLevelItem(row)
        self.tree.setVisible(True)
        self.btn_toggle = button("", "Icon", "up", t("batch_toggle"))
        self.btn_toggle.setAccessibleName(t("batch_toggle"))
        set_icon(self.btn_toggle, 14)
        self.btn_toggle.clicked.connect(self._toggle_tree)

        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(self.title, 1)
        for w in (self.state, self.btn_cancel, self.btn_retry, self.btn_open, self.btn_toggle):
            top.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.bar)
        lay.addWidget(self.stats)
        lay.addWidget(self.errors)
        lay.addWidget(self.tree)

        self.btn_cancel.clicked.connect(lambda: manager.cancel(batch.id))
        self.btn_retry.clicked.connect(lambda: manager.retry_failed(batch.id))
        self.btn_open.clicked.connect(self._open)
        for it in batch.items:
            self.update_item(it.track.video_id)
        self.update_batch()
        self.apply_scale()

    def apply_scale(self):
        self.layout().setContentsMargins(px(14), px(8), px(10), px(10))
        self.layout().setSpacing(px(7))
        self.tree.setColumnWidth(3, px(40))
        self._fit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        """Holat ustuni: kartaning yarmidan oshmaydi (qo'shiq nomiga joy qolsin). Balandlik - qatorlar soniga
        qarab (qator balandligi uslub qo'llangandan keyin aniq bo'ladi)."""
        self.tree.setColumnWidth(2, min(px(400), self.width() // 2))
        self.tree.setFixedHeight(min(px(300), self.tree.sizeHintForRow(0) * len(self.items) + 2))

    def _sync_toggle(self, it, row):
        """⏸/▶ tugmasi faqat tugamagan elementlarda. Tugaganda olib tashlanadi: yashirish yetmaydi -
        QTreeWidget qator vidjetlarini joylashtirishda qayta ko'rsatib yuboradi."""
        vid = it.track.video_id
        tb = self.toggles.get(vid)
        if it.status in ST_FINAL:
            if tb is not None:
                self.tree.removeItemWidget(row, 3)
                del self.toggles[vid]
            return None
        if tb is None:
            tb = button("", "Icon", "pause", tooltip=t("pause"))
            tb.setAccessibleName(t("pause"))
            set_icon(tb, 14)
            tb.clicked.connect(lambda _=False, x=it: self._toggle(x))
            self.tree.setItemWidget(row, 3, tb)
            self.toggles[vid] = tb
        return tb

    def _toggle(self, it):
        if it.status == ST_PAUSE:
            self.manager.resume_item(self.batch.id, it.uid)
        else:
            self.manager.pause_item(self.batch.id, it.uid)

    def _toggle_tree(self):
        self.tree.setVisible(not self.tree.isVisible())
        self.btn_toggle.setProperty("icon_name", "up" if self.tree.isVisible() else "down")
        refresh_icon(self.btn_toggle)

    def _open(self):
        b = self.batch
        open_folder(b.zip_path if b.zip_path else (b.target_dir or b.out_dir))

    def update_item(self, video_id: str):
        row = self.items.get(video_id)
        it = next((x for x in self.batch.items if x.track.video_id == video_id), None)
        if row is None or it is None:
            return
        txt = t(_ST_KEY.get(it.status, "st_wait"))
        if it.status == ST_RUN:
            txt += f" {int(it.progress * 100)}%"
        det = item_detail(it)
        if det:
            txt += " · " + det
        if it.message and it.message != txt:      # "bekor qilindi — bekor qilindi" bo'lmasin
            txt += f" — {it.message}"
        row.setText(2, txt)
        row.setToolTip(2, it.message or txt)
        row.setToolTip(1, it.path or "")
        col = {ST_DONE: C["ok"], ST_ERR: C["err"], ST_RUN: C["text"], ST_NET: C["text"]}.get(it.status, C["text2"])
        row.setForeground(2, QColor(col))
        tb = self._sync_toggle(it, row)
        if tb is not None:
            paused = it.status == ST_PAUSE
            if tb.property("icon_name") != ("play" if paused else "pause"):
                tb.setProperty("icon_name", "play" if paused else "pause")
                tb.setToolTip(t("resume" if paused else "pause"))
                tb.setAccessibleName(t("resume" if paused else "pause"))
                refresh_icon(tb)

    def update_batch(self):
        b = self.batch
        c = b.counts()
        self.bar.setValue(int(b.overall() * 1000))
        stats = t("batch_stats", done=c[ST_DONE], total=b.total, err=c[ST_ERR], skip=c[ST_SKIP])
        r = batch_rate(b)
        if r["total"]:
            pre = "≈" if r["estimated"] else ""
            stats += f" · {fmt_size(r['done'])} / {pre}{fmt_size(r['total'])}"
        if r["speed"] > 0:
            stats += " · " + fmt_speed(r["speed"])
        if r["eta"] >= 0:
            stats += " · " + ("~" if r["estimated"] else "") + fmt_eta(r["eta"])
        self.stats.setText(stats)
        pending = any(x.status in ST_PENDING for x in b.items)
        paused = c[ST_PAUSE]
        if pending:
            self.state.setText(t("batch_running"))
        elif paused:
            self.state.setText(t("batch_paused", n=paused))
        else:
            self.state.setText(t("batch_done"))
        failed = [x for x in b.items if x.status in (ST_ERR, ST_CANCEL)]
        self.btn_cancel.setVisible(not b.complete)
        self.btn_retry.setVisible(b.finished and bool(failed))
        self.btn_open.setVisible(b.finished and c[ST_DONE] > 0)
        errs = [x for x in b.items if x.status == ST_ERR]
        if b.finished and errs:
            lines = [f"• {x.track.title}: {x.message}" for x in errs[:8]]
            if len(errs) > 8:
                lines.append(f"… +{len(errs) - 8}")
            self.errors.setText(t("errors_list") + "\n" + "\n".join(lines))
            self.errors.show()
        else:
            self.errors.hide()
        if b.finished and b.zip_path:
            self.stats.setText(self.stats.text() + " · " + t("zip_saved", path=b.zip_path))


class DownloadsPage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, with_actions=False, parent=parent)
        self.manager = ctx.manager
        self.cards: dict[str, BatchCard] = {}
        self.lay.addWidget(label(t("nav_downloads"), "H1"))

        tabs = QHBoxLayout()
        tabs.setSpacing(4)
        self.grp = QButtonGroup(self)
        self.tab_q = button(t("queue"), "Tab")
        self.tab_h = button(t("history"), "Tab")
        for i, b in enumerate((self.tab_q, self.tab_h)):
            b.setCheckable(True)
            self.grp.addButton(b, i)
            tabs.addWidget(b)
        self.tab_q.setChecked(True)
        tabs.addStretch(1)
        self.sort = QComboBox()
        self.sort.setToolTip(t("sort_by"))
        self.sort.setAccessibleName(t("sort_by"))
        for k in SORTS:
            self.sort.addItem(t("sort_" + k), k)
        cur = ctx.settings.get("dl_sort")
        self.sort.setCurrentIndex(SORTS.index(cur) if cur in SORTS else 0)
        self.btn_pause_all = button(t("pause_all"), "Compact", "pause")
        self.btn_resume_all = button(t("resume_all"), "Compact", "play")
        self.btn_cancel_all = button(t("cancel_all"), "Compact")
        self.btn_clear = button(t("clear_finished"), "Compact")
        self.btn_folder = button(t("open_folder"))
        self.btn_clear_hist = button(t("clear_history"))
        for b in (self.btn_pause_all, self.btn_resume_all):
            set_icon(b, 14)
        tabs.addWidget(self.btn_clear_hist)
        tabs.addWidget(self.sort)
        # yuklash papkasi: shu yerning o'zida o'zgartirish mumkin
        folder = QFrame()
        folder.setObjectName("ActionBar")
        drow = QHBoxLayout(folder)
        self.drow = drow
        drow.addWidget(label(t("s_folder") + ":", "Muted"))
        self.dir_label = ElideLabel("")
        self.dir_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        drow.addWidget(self.dir_label, 1)
        self.btn_change_dir = button(t("change_folder"))
        self.btn_change_dir.clicked.connect(lambda: self.set_dir())
        drow.addWidget(self.btn_change_dir)
        drow.addWidget(self.btn_folder)
        self.lay.addWidget(folder)
        self.lay.addLayout(tabs)
        self._show_dir()
        # navbat amallari alohida qatorda (bitta qatorga sig'maydi va sahifani kengaytirib yuboradi)
        self.qactions = QWidget()
        from .links_page import FlowLayout
        qa = FlowLayout(self.qactions, spacing=6)     # tor oynada ikkinchi qatorga o'tadi
        self.qa_lay = qa
        for b in (self.btn_pause_all, self.btn_resume_all, self.btn_cancel_all, self.btn_clear):
            qa.addWidget(b)
        self.lay.addWidget(self.qactions)

        self.stack = CurrentStack()
        # navbat
        qw = QWidget()
        self.qlay = QVBoxLayout(qw)
        self.qlay.setContentsMargins(0, 0, 0, 0)
        self.qlay.setSpacing(10)
        self.empty = label(t("no_downloads"), "Muted")
        self.qlay.addWidget(self.empty)
        self.qlay.addStretch(1)
        # navbat - ro'yxat: faqat shu ro'yxat o'z ichida aylanadi (sahifa aylanmaydi)
        from PySide6.QtWidgets import QScrollArea
        self.qscroll = QScrollArea()
        self.qscroll.setObjectName("DlQueue")
        self.qscroll.setWidgetResizable(True)
        self.qscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.qscroll.setFrameShape(QFrame.Shape.NoFrame)
        qw.setObjectName("ScrollBody")
        self.qscroll.setWidget(qw)
        self.stack.addWidget(self.qscroll)
        # tarix
        self.hist = QTreeWidget()
        self.hist.setObjectName("DlHistory")
        self.hist.setColumnCount(4)
        self.hist.setHeaderLabels([t("date_col"), t("songs"), t("size_col"), t("path_col")])
        self.hist.setRootIsDecorated(False)
        self.hist.setUniformRowHeights(True)
        h = self.hist.header()
        h.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        h.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        h.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(False)
        self.hist.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.hist.itemDoubleClicked.connect(lambda it, _c: open_folder(it.data(0, Qt.ItemDataRole.UserRole)))
        self.stack.addWidget(self.hist)
        self.lay.addWidget(self.stack, 1)

        self.grp.idClicked.connect(self._tab)
        self.sort.currentIndexChanged.connect(self._sort_changed)
        self.btn_cancel_all.clicked.connect(self._cancel_all)
        self.btn_pause_all.clicked.connect(self.manager.pause_all)
        self.btn_resume_all.clicked.connect(self.manager.resume_all)
        self.btn_clear.clicked.connect(self._clear_finished)
        self.btn_folder.clicked.connect(self._open_dir)
        self.btn_clear_hist.clicked.connect(self._clear_history)

        self.manager.batch_added.connect(self._added)
        self.manager.item_changed.connect(self._item)
        self.manager.batch_changed.connect(self._batch)
        self.manager.batch_finished.connect(self._batch)
        self.manager.batch_finished.connect(self._batch_done)
        self.manager.history_changed.connect(self.refresh_history)
        self._hist_stale = True
        for b in self.manager.batches:
            self._added(b)
        self._tab(0)

    def apply_scale(self):
        super().apply_scale()
        self.drow.setContentsMargins(px(12), px(6), px(8), px(6))
        self.drow.setSpacing(px(8))
        for c in self.cards.values():
            c.apply_scale()
        self._fit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _fit(self):
        self.hist.setColumnWidth(3, self.width() * 3 // 10)

    def _open_dir(self):
        d = self.manager.out_dir()
        try:
            os.makedirs(d, exist_ok=True)
        except OSError as e:               # disk uzilgan yoki ruxsat yo'q
            self.ctx.toast(friendly(e), error=True)
            return
        open_folder(d)

    def _show_dir(self):
        d = self.manager.out_dir()
        self.dir_label.setText(d)
        self.dir_label.setToolTip(d)

    def set_dir(self, d: str | None = None):
        """Yuklash papkasini o'zgartirish (d berilmasa - tanlash oynasi). Yangi yuklashlarga ta'sir qiladi."""
        if d is None:
            d = QFileDialog.getExistingDirectory(self, t("s_folder"), self.manager.out_dir())
        if not d:
            return
        self.ctx.settings.set("download_dir", os.path.normpath(d))
        self._show_dir()
        sp = getattr(self.ctx, "settings_page", None)
        if sp is not None and hasattr(sp, "ed_dir"):
            sp.ed_dir.setText(self.manager.out_dir())

    def showEvent(self, e):
        super().showEvent(e)
        self._show_dir()  # sozlamalarda o'zgargan bo'lishi mumkin

    def _tab(self, i):
        self.stack.setCurrentIndex(i)
        self.tab_q.setChecked(i == 0)
        self.tab_h.setChecked(i == 1)
        self.qactions.setVisible(i == 0)
        self.btn_clear_hist.setVisible(i == 1)
        if i == 1:
            self._fill_history()

    def _added(self, batch):
        card = BatchCard(batch, self.manager)
        self.cards[batch.id] = card
        self.qlay.insertWidget(0, card)
        self.empty.hide()
        self._resort()

    # ------------------------------------------------------------ saralash
    def sort_key(self) -> str:
        return self.sort.currentData() or "new"

    def _sort_changed(self, *_):
        self.ctx.settings.set("dl_sort", self.sort_key())
        self._resort()
        self._hist_stale = True
        if self.stack.currentIndex() == 1:
            self._fill_history()

    def _batch_order(self) -> list:
        k = self.sort_key()
        cards = list(self.cards.values())
        if k == "name":
            return sorted(cards, key=lambda c: c.batch.name.casefold())
        if k in ("big", "small"):
            # hajmi noma'lum partiyalar har doim oxirida
            known = [c for c in cards if batch_rate(c.batch)["total"]]
            rest = [c for c in cards if c not in known]
            known.sort(key=lambda c: batch_rate(c.batch)["total"], reverse=(k == "big"))
            return known + sorted(rest, key=lambda c: -c.batch.created)
        return sorted(cards, key=lambda c: c.batch.created, reverse=(k != "old"))

    def _resort(self):
        for i, card in enumerate(self._batch_order()):
            if self.qlay.indexOf(card) != i:
                self.qlay.removeWidget(card)
                self.qlay.insertWidget(i, card)

    def card_order(self) -> list[str]:
        """Ekrandagi partiyalar tartibi (id) - testlar uchun."""
        out = []
        for i in range(self.qlay.count()):
            w = self.qlay.itemAt(i).widget()
            if isinstance(w, BatchCard):
                out.append(w.batch.id)
        return out

    def _item(self, bid, vid):
        c = self.cards.get(bid)
        if c:
            c.update_item(vid)

    def _batch(self, bid):
        c = self.cards.get(bid)
        if c:
            c.update_batch()

    def _batch_done(self, _bid):
        if self.sort_key() in ("big", "small"):
            self._resort()

    def _cancel_all(self):
        if ask(self, t("cancel_all"), t("cancel_all_q")):
            self.manager.cancel(None)

    def _clear_finished(self):
        self.manager.clear_finished()
        for bid in list(self.cards):
            if not self.manager.get(bid):
                self.cards.pop(bid).deleteLater()
        self.empty.setVisible(not self.cards)

    def refresh_theme(self):
        """Mavzu/masshtab o'zgardi: qatorlarga qo'lda berilgan ranglar yangilanadi."""
        for c in self.cards.values():
            for vid in c.items:
                c.update_item(vid)
        self.refresh_history()

    def refresh_history(self):
        self._hist_stale = True
        if self.stack.currentIndex() == 1:
            self._fill_history()

    def _fill_history(self):
        if not self._hist_stale:
            return
        self._hist_stale = False
        self.hist.clear()
        items = self.ctx.history.recent(500)
        if not items:
            self.hist.addTopLevelItem(QTreeWidgetItem(["", t("hist_empty"), "", ""]))
            return
        rows = [(x, self.ctx.history.size(x.get("path") or "")) for x in items]
        name = lambda x: f"{x.get('artist', '')} - {x.get('title', '')}".strip(" -").casefold()  # noqa: E731
        k = self.sort_key()
        if k == "old":
            rows.sort(key=lambda r: r[0].get("time", 0))
        elif k in ("big", "small"):
            # fayli yo'q yozuvlar oxirida
            rows.sort(key=lambda r: (r[1] <= 0, -r[1] if k == "big" else r[1]))
        elif k == "name":
            rows.sort(key=lambda r: name(r[0]))
        else:
            rows.sort(key=lambda r: -r[0].get("time", 0))
        for x, size in rows:
            when = datetime.datetime.fromtimestamp(x.get("time", 0)).strftime("%d.%m.%Y %H:%M")
            it = QTreeWidgetItem([when, f"{x.get('artist', '')} - {x.get('title', '')}",
                                  t("file_missing_short") if size < 0 else fmt_size(size) if size else "—",
                                  x.get("path", "")])
            if size < 0:
                for col in range(4):
                    it.setForeground(col, QColor(C["warn" if col == 2 else "text3"]))
            it.setTextAlignment(2, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it.setData(0, Qt.ItemDataRole.UserRole, x.get("path", ""))
            it.setToolTip(3, x.get("path", ""))
            self.hist.addTopLevelItem(it)

    def _clear_history(self):
        if ask(self, t("clear_history"), t("clear_history_q")):
            self.ctx.history.clear()
            self._hist_stale = True
            self._fill_history()
            self.ctx.refresh_lists()
