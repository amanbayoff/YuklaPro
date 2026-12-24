"""Sahifalar ustidagi xabar paneli: yt-dlp yoki dastur yangilanishi - "Yangilash" taklifi,
yuklanish foizi yoki "Qayta ishga tushirish"."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout

from app.i18n import t

from .scale import px, set_icon
from .widgets import button, label


class UpdateBar(QFrame):
    update_clicked = Signal()
    app_update_clicked = Signal()
    cookies_clicked = Signal()
    restart_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Notice")
        lay = QHBoxLayout(self)
        lay.setSpacing(10)
        self.text = label("", None, wrap=True)
        self.btn_update = button(t("upd_btn"), "Primary", "download")
        self.btn_restart = button(t("restart_btn"), "Primary")
        self.btn_cookies = button(t("login_btn"), "Primary")
        self.btn_cookies.clicked.connect(self.cookies_clicked)
        self.btn_cookies.hide()
        self.btn_close = button("", "Icon", "close", t("close"))
        self.btn_close.setAccessibleName(t("close"))
        set_icon(self.btn_close, 16)
        lay.addWidget(self.text, 1)
        lay.addWidget(self.btn_update)
        lay.addWidget(self.btn_restart)
        lay.addWidget(self.btn_cookies)
        lay.addWidget(self.btn_close)
        self.btn_update.clicked.connect(self._update)
        self.btn_restart.clicked.connect(self.restart_clicked)
        self.btn_close.clicked.connect(self.hide)
        self.mode = ""
        self._app_state = ""
        self.apply_scale()
        self.hide()

    def apply_scale(self):
        self.layout().setContentsMargins(px(20), px(5), px(18), px(5))

    def _update(self):
        (self.app_update_clicked if self.mode == "app" else self.update_clicked).emit()

    def show_offer(self, err: str):
        self.mode = "offer"
        self.btn_cookies.hide()
        self.text.setText(t("upd_offer", e=err))
        self.btn_update.setEnabled(True)
        self.btn_update.show()
        self.btn_restart.hide()
        self.show()

    def show_progress(self, text: str, busy: bool = True):
        if self.mode == "offer" and self.isVisible():
            self.text.setText(text)
            self.btn_update.setEnabled(not busy)

    def show_restart(self, ver: str):
        self.mode = "restart"
        self.btn_cookies.hide()
        self.text.setText(t("upd_restart_msg", v=ver))
        self.btn_update.hide()
        self.btn_restart.show()
        self.show()

    def show_app(self, au):
        """Dastur yangilanishi (ui.app_update.AppUpdate). Holat o'zgarganda qayta ko'rinadi (✕ dan keyin ham),
        yt-dlp taklifi ochiq bo'lsa uni yopmaydi."""
        from .app_update import APPLY_FAILED, AVAILABLE, DOWNLOADING, ERROR, READY
        if au.state not in (AVAILABLE, DOWNLOADING, READY, ERROR, APPLY_FAILED):
            if self.mode == "app":
                self.hide()
            return
        if self.isVisible() and self.mode in ("offer", "login"):
            return
        if au.state == ERROR and self.mode != "app":
            return  # jim tekshirish xatosi panelda ko'rsatilmaydi
        changed = au.state != self._app_state
        self._app_state = au.state
        self.mode = "app"
        self.btn_cookies.hide()
        self.text.setText(au.text())
        self.btn_update.setVisible(au.state == AVAILABLE)
        self.btn_update.setEnabled(True)
        self.btn_restart.setText(t("app_retry_btn") if au.state == APPLY_FAILED else t("restart_btn"))
        self.btn_restart.setVisible(au.state in (READY, APPLY_FAILED))
        if changed:
            self.show()

    def show_login(self, text: str):
        """Video faqat akkaunt bilan ochiladi: kukilarni ulashni taklif qilish (faqat shu payt so'raladi)."""
        self.mode = "login"
        self.text.setText(text)
        self.btn_update.hide()
        self.btn_restart.hide()
        self.btn_cookies.show()
        self.show()
