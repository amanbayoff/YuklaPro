"""Mini-pleer: asosiy oyna yashiriladi, ekranning o'ng pastida kichik, doim ustida turadigan oyna qoladi
(qo'shiq nomi, ijrochi, ⏮ ⏯ ⏭ ⏹, to'liq oynaga qaytish, dasturdan chiqish). Pastki pleer (ui/player.py) orqali
ishlaydi."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QStyle, QStyleOption, QVBoxLayout

from app.i18n import t

from .player import Cover
from .scale import apply_icons, px, set_icon
from .titlebar import start_move
from .widgets import ElideLabel, button, refresh_icon

MARGIN = 16


class MiniPlayer(QFrame):
    restore_requested = Signal()
    quit_requested = Signal()

    def __init__(self, player, parent=None):
        super().__init__(None)   # alohida yuqori darajadagi oyna (asosiy oyna yashirilganda ham ko'rinadi)
        self.player = player
        self.setObjectName("MiniPlayer")
        self.setWindowTitle("YuklaPro")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)    # yumaloq burchaklar
        self.cover = Cover()
        self.title = ElideLabel("", "H3")
        self.sub = ElideLabel("", "Small")
        self.btn_prev = button("", "Icon", "prev", t("mini_prev"))
        self.btn_play = button("", "Play", "play", t("mini_play"))
        self.btn_next = button("", "Icon", "next", t("mini_next"))
        self.btn_stop = button("", "Icon", "stop", t("mini_stop"))
        self.btn_restore = button("", "Icon", "win_max", t("mini_restore"))
        self.btn_quit = button("", "Icon", "power", t("quit_app"))
        for b in (self.btn_prev, self.btn_play, self.btn_next, self.btn_stop, self.btn_restore, self.btn_quit):
            b.setAccessibleName(b.toolTip())
            set_icon(b, 18)

        lay = QVBoxLayout(self)
        self.lay = lay
        lay.setSpacing(2)
        top = QHBoxLayout()
        self.top_lay = top
        top.addWidget(self.cover)
        info = QVBoxLayout()
        info.setSpacing(0)
        info.addWidget(self.title)
        info.addWidget(self.sub)
        top.addLayout(info, 1)
        top.addWidget(self.btn_restore)
        top.addWidget(self.btn_quit)
        lay.addLayout(top)
        ctr = QHBoxLayout()
        ctr.setSpacing(6)
        ctr.addStretch(1)
        for b in (self.btn_prev, self.btn_play, self.btn_next, self.btn_stop):
            ctr.addWidget(b)
        ctr.addStretch(1)
        lay.addLayout(ctr)

        self.btn_prev.clicked.connect(player.prev)
        self.btn_play.clicked.connect(player.toggle)
        self.btn_next.clicked.connect(player.next)
        self.btn_stop.clicked.connect(player.stop)
        self.btn_restore.clicked.connect(self.restore_requested)
        self.btn_quit.clicked.connect(self.quit_requested)
        player.state_changed.connect(self.sync)
        self.setFocus()        # ochilganda birinchi tugmada fokus halqasi turmasin
        self.apply_scale()
        self.sync()

    def apply_scale(self):
        self.lay.setContentsMargins(px(12), px(9), px(9), px(9))
        self.top_lay.setSpacing(px(8))
        self.cover.set_size(px(38))
        self.setFixedSize(px(340), px(116))
        apply_icons(self)

    def paintEvent(self, _e):
        """Shaffof oynada fonni Qt o'zi chizmaydi: QSS dagi yumaloq fon va hoshiya shu yerda."""
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, QPainter(self), self)

    def sync(self):
        p = self.player
        title, sub = p.display()
        self.title.setText(title or t("player_idle"))
        self.sub.setText(sub)
        self.cover.set_url(p.current.thumb if p.current is not None else "")
        playing = p.is_playing
        self.btn_play.setProperty("icon_name", "pause" if playing else "play")
        self.refresh_theme()
        self.btn_play.setEnabled(p.has_media())
        self.btn_stop.setEnabled(p.has_media())
        self.btn_prev.setEnabled(p.btn_prev.isEnabled())
        self.btn_next.setEnabled(p.btn_next.isEnabled())

    def refresh_theme(self):
        for b in (self.btn_prev, self.btn_play, self.btn_next, self.btn_stop, self.btn_restore, self.btn_quit):
            refresh_icon(b)

    def place(self, screen=None):
        """Ekranning ish maydoni (vazifalar paneli chiqarib tashlangan) o'ng pastki burchagiga. screen - asosiy
        oyna turgan monitor (bir nechta monitor bo'lsa mini-pleer o'sha yerda chiqadi)."""
        scr = screen or self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return
        if self.windowHandle() is not None and self.windowHandle().screen() is not scr:
            self.windowHandle().setScreen(scr)
        g = scr.availableGeometry()
        m = px(MARGIN)
        self.move(g.right() - self.width() - m + 1, g.bottom() - self.height() - m + 1)

    def closeEvent(self, e):
        # Alt+F4 va h.k.: asosiy oyna yashirin qolib, dastur ko'rinmay qolmasin - to'liq oyna qaytadi
        if self.isVisible():
            self.restore_requested.emit()
        super().closeEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and start_move(self):
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.restore_requested.emit()
            e.accept()
            return
        super().mouseDoubleClickEvent(e)
