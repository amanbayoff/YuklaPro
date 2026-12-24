"""Yuklashlar sahifasi: navbat (partiyalar), progress, xatolar, tarix."""
from __future__ import annotations

import datetime
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
                               QProgressBar, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from app.i18n import t
from app.rate import fmt_eta, fmt_size, fmt_speed
from app.models import ST_CANCEL, ST_DONE, ST_ERR, ST_FINAL, ST_NET, ST_PAUSE, ST_PENDING, ST_RUN, ST_SKIP, ST_WAIT

from .pages import ScrollPage
from .theme import C
from .scale import px
from .widgets import CurrentStack, ElideLabel, ask, button, label, refresh_icon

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
        self.state = label("", "Muted")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.stats = label("", "Small", wrap=True)  # ZIP yo'li uzun bo'lishi mumkin: kartani kengaytirmasin
        self.btn_cancel = button(t("cancel"))
        self.btn_retry = button(t("retry_failed"))
        self.btn_open = button(t("open_folder"), "Primary", "folder")
        self.errors = label("", "Small", wrap=True)
        self.errors.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.tree = QTreeWidget()
        self.tree.setObjectName("DlTree")
        self.tree.setColumnCount(4)
        self.tree.setHeaderLabels(["#", t("songs"), "", ""])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(2, 400)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(3, 44)
        self.items: dict[str, QTreeWidgetItem] = {}
        self.toggles: dict[str, object] = {}   # video_id -> ⏸/▶ tugmasi
        for i, it in enumerate(batch.items, 1):
            row = QTreeWidgetItem([str(i), f"{it.track.artist_text} - {it.track.title}", "", ""])
            self.items[it.track.video_id] = row
            self.tree.addTopLevelItem(row)
        self.tree.setFixedHeight(min(px(300), px(34) + px(30) * len(batch.items)))
        self.tree.setVisible(True)
        self.btn_toggle = button("▾", "Link")
        self.btn_toggle.clicked.connect(self._toggle_tree)

        top = QHBoxLayout()
        top.addWidget(self.title, 1)
        top.addSpacing(10)
        top.addWidget(self.state)
        top.addWidget(self.btn_cancel)
        top.addWidget(self.btn_retry)
        top.addWidget(self.btn_open)
        top.addWidget(self.btn_toggle)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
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
            tb.setFixedSize(32, 26)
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
        self.btn_toggle.setText("▾" if self.tree.isVisible() else "▸")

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
        if it.message:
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
            self.errors.setStyleSheet(f"color: {C['err']};")
            self.errors.show()
        else:
            self.errors.hide()
        if b.finished and b.zip_path:
            self.stats.setText(self.stats.text() + " · " + t("zip_saved", path=b.zip_path))


class WebFilesCard(QFrame):
    """Ichki brauzerdan yuklangan oddiy fayllar (pdf, zip, rasm...): QWebEngineDownloadRequest bo'yicha progress.
    Tugagani tarixga ham yoziladi."""

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.ctx = ctx
        self.reqs: list = []
        self.rows: dict[int, QTreeWidgetItem] = {}
        self.btns: dict[int, object] = {}
        self.meters: dict[int, object] = {}
        self.tree = QTreeWidget()
        self.tree.setObjectName("DlTree")
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([t("web_files_name"), "", ""])
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        hdr = self.tree.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.tree.setColumnWidth(1, 360)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.tree.setColumnWidth(2, 44)
        self.tree.itemDoubleClicked.connect(lambda it, _c: open_folder(it.data(0, Qt.ItemDataRole.UserRole)))
        self.btn_clear = button(t("clear_finished"))
        self.btn_clear.clicked.connect(self.clear_finished)
        top = QHBoxLayout()
        top.addWidget(label(t("web_files"), "H3"), 1)
        top.addWidget(self.btn_clear)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        lay.addLayout(top)
        lay.addWidget(self.tree)
        self._fit()

    def _fit(self):
        self.tree.setFixedHeight(min(px(260), px(34) + px(30) * max(1, len(self.reqs))))

    @staticmethod
    def path_of(req) -> str:
        return os.path.join(req.downloadDirectory(), req.downloadFileName())

    def add(self, req):
        from app.rate import RateMeter
        key = id(req)
        self.reqs.insert(0, req)
        row = QTreeWidgetItem([req.downloadFileName(), "", ""])
        row.setData(0, Qt.ItemDataRole.UserRole, self.path_of(req))
        row.setToolTip(0, self.path_of(req))
        self.tree.insertTopLevelItem(0, row)
        self.rows[key] = row
        self.meters[key] = RateMeter()
        btn = button("", "Icon", "close", tooltip=t("cancel"))
        btn.setFixedSize(32, 26)
        btn.clicked.connect(lambda _=False, r=req: self._action(r))
        self.tree.setItemWidget(row, 2, btn)
        self.btns[key] = btn
        req.receivedBytesChanged.connect(lambda r=req: self.update_req(r))
        req.totalBytesChanged.connect(lambda r=req: self.update_req(r))
        req.stateChanged.connect(lambda _s, r=req: self.update_req(r))
        self._fit()
        self.update_req(req)

    def _action(self, req):
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        if req.state() == D.DownloadState.DownloadInProgress:
            req.cancel()
        else:
            open_folder(self.path_of(req))

    def update_req(self, req):
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        key = id(req)
        row = self.rows.get(key)
        if row is None:
            return
        st = req.state()
        done, total = int(req.receivedBytes()), int(req.totalBytes())
        m = self.meters[key]
        if st == D.DownloadState.DownloadInProgress:
            m.update(done, max(total, 0))
            parts = [t("st_run") + (f" {int(done * 100 / total)}%" if total > 0 else "")]
            parts.append(f"{fmt_size(done)} / {fmt_size(total)}" if total > 0 else fmt_size(done))
            if m.speed > 0:
                parts.append(fmt_speed(m.speed))
            txt, col = " · ".join(parts), C["text"]
        elif st == D.DownloadState.DownloadCompleted:
            txt, col = t("st_done") + " · " + fmt_size(done), C["ok"]
        elif st == D.DownloadState.DownloadCancelled:
            txt, col = t("st_cancel"), C["text2"]
        elif st == D.DownloadState.DownloadInterrupted:
            txt, col = t("st_error") + " — " + req.interruptReasonString(), C["err"]
        else:
            txt, col = t("st_wait"), C["text2"]
        row.setText(1, txt)
        row.setToolTip(1, txt)
        row.setForeground(1, QColor(col))
        btn = self.btns.get(key)
        if btn is not None and st != D.DownloadState.DownloadInProgress and btn.property("icon_name") != "folder":
            btn.setProperty("icon_name", "folder")
            btn.setToolTip(t("open_folder"))
            refresh_icon(btn)
        if st == D.DownloadState.DownloadCompleted and not getattr(req, "_yp_logged", False):
            req._yp_logged = True
            self._to_history(req)

    def _to_history(self, req):
        """Tugagan fayl "Tarix"ga (musiqa/video yozuvlari bilan bir ro'yxatda)."""
        from types import SimpleNamespace
        path = self.path_of(req)
        rec = SimpleNamespace(video_id="file:" + path, key="", file_title=req.downloadFileName(),
                              artist_text=(req.url().host() or "").removeprefix("www."), base="")
        try:
            self.ctx.history.add(rec, path)
            self.ctx.manager.history_changed.emit()
        except Exception:  # noqa: BLE001 - tarix yozilmasa ham yuklash tugagan
            pass

    def clear_finished(self):
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        keep = []
        for req in self.reqs:
            key = id(req)
            if req.state() in (D.DownloadState.DownloadInProgress, D.DownloadState.DownloadRequested):
                keep.append(req)
                continue
            row = self.rows.pop(key, None)
            self.btns.pop(key, None)
            self.meters.pop(key, None)
            if row is not None:
                self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(row))
        self.reqs = keep
        self._fit()
        self.setVisible(bool(self.reqs))

    def active(self) -> int:
        from PySide6.QtWebEngineCore import QWebEngineDownloadRequest as D
        return sum(1 for r in self.reqs if r.state() == D.DownloadState.DownloadInProgress)


class DownloadsPage(ScrollPage):
    def __init__(self, ctx, parent=None):
        super().__init__(ctx, with_actions=False, parent=parent)
        self.manager = ctx.manager
        self.cards: dict[str, BatchCard] = {}
        self.web_card = None          # ichki brauzerdan oddiy fayllar (WebFilesCard), birinchisida yaratiladi
        self.lay.addWidget(label(t("nav_downloads"), "H1"))

        tabs = QHBoxLayout()
        self.grp = QButtonGroup(self)
        self.tab_q = button(t("queue"), "Chip")
        self.tab_h = button(t("history"), "Chip")
        for i, b in enumerate((self.tab_q, self.tab_h)):
            b.setCheckable(True)
            self.grp.addButton(b, i)
            tabs.addWidget(b)
        self.tab_q.setChecked(True)
        tabs.addStretch(1)
        tabs.addWidget(label(t("sort_by"), "Muted"))
        self.sort = QComboBox()
        for k in SORTS:
            self.sort.addItem(t("sort_" + k), k)
        cur = ctx.settings.get("dl_sort")
        self.sort.setCurrentIndex(SORTS.index(cur) if cur in SORTS else 0)
        tabs.addWidget(self.sort)
        tabs.addSpacing(8)
        self.btn_pause_all = button(t("pause_all"), None, "pause")
        self.btn_resume_all = button(t("resume_all"), None, "play")
        self.btn_cancel_all = button(t("cancel_all"))
        self.btn_clear = button(t("clear_finished"))
        self.btn_folder = button(t("open_folder"), None, "folder")
        self.btn_clear_hist = button(t("clear_history"))
        for b in (self.btn_folder, self.btn_clear_hist):
            tabs.addWidget(b)
        self.lay.addLayout(tabs)
        # yuklash papkasi: shu yerning o'zida o'zgartirish mumkin
        drow = QHBoxLayout()
        drow.addWidget(label(t("s_folder") + ":", "Muted"))
        self.dir_label = ElideLabel("", "Small")
        self.dir_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        drow.addWidget(self.dir_label, 1)
        self.btn_change_dir = button(t("change_folder"), None, "folder")
        self.btn_change_dir.clicked.connect(lambda: self.set_dir())
        drow.addWidget(self.btn_change_dir)
        self.lay.addLayout(drow)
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
        self.qlay.setSpacing(14)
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
        self.hist.setColumnWidth(3, 320)
        self.hist.itemDoubleClicked.connect(lambda it, _c: open_folder(it.data(0, Qt.ItemDataRole.UserRole)))
        self.stack.addWidget(self.hist)
        self.lay.addWidget(self.stack, 1)

        self.grp.idClicked.connect(self._tab)
        self.sort.currentIndexChanged.connect(self._sort_changed)
        self.btn_cancel_all.clicked.connect(self._cancel_all)
        self.btn_pause_all.clicked.connect(self.manager.pause_all)
        self.btn_resume_all.clicked.connect(self.manager.resume_all)
        self.btn_clear.clicked.connect(self._clear_finished)
        self.btn_folder.clicked.connect(lambda: open_folder(self._ensure_dir()))
        self.btn_clear_hist.clicked.connect(self._clear_history)

        self.manager.batch_added.connect(self._added)
        self.manager.item_changed.connect(self._item)
        self.manager.batch_changed.connect(self._batch)
        self.manager.batch_finished.connect(self._batch)
        self.manager.batch_finished.connect(lambda _bid: self.sort_key() in ("big", "small") and self._resort())
        self.manager.history_changed.connect(self.refresh_history)
        self._hist_stale = True
        for b in self.manager.batches:
            self._added(b)
        self._tab(0)

    def _ensure_dir(self):
        d = self.manager.out_dir()
        os.makedirs(d, exist_ok=True)
        return d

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

    def add_web_download(self, req):
        """Ichki brauzerdan oddiy fayl (MainWindow._web_download): navbat ro'yxatining tepasida alohida karta."""
        if getattr(self, "web_card", None) is None:
            self.web_card = WebFilesCard(self.ctx)
            self.qlay.insertWidget(0, self.web_card)
        self.web_card.show()
        self.web_card.add(req)
        self.empty.hide()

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
        off = 1 if getattr(self, "web_card", None) is not None else 0     # brauzer fayllari kartasi doim tepada
        for i, card in enumerate(self._batch_order(), off):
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

    def _cancel_all(self):
        if ask(self, t("cancel_all"), t("cancel_all_q")):
            self.manager.cancel(None)

    def _clear_finished(self):
        self.manager.clear_finished()
        for bid in list(self.cards):
            if not self.manager.get(bid):
                self.cards.pop(bid).deleteLater()
        if getattr(self, "web_card", None) is not None:
            self.web_card.clear_finished()
        self.empty.setVisible(not self.cards and not (self.web_card is not None and self.web_card.isVisible()))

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
                    it.setForeground(col, QColor(C["text3"]))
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
