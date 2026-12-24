""""Dastur haqida": ikonka, versiya, muallif va ijtimoiy tarmoqlar."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QVBoxLayout

from app.i18n import t
from app.paths import APP_NAME, APP_VERSION, asset

from .scale import px, set_icon
from .widgets import button, label

AUTHOR = "Ibrohim Amanbayev"
SINCE = (2026, 12, 4)
USERNAME = "amanbayoff"
SOCIALS = (   # (ikonka, nom, havola)
    ("telegram", "Telegram", f"https://t.me/{USERNAME}"),
    ("instagram", "Instagram", f"https://instagram.com/{USERNAME}"),
    ("tiktok", "TikTok", f"https://www.tiktok.com/@{USERNAME}"),
)


class AboutDialog(QDialog):
    def __init__(self, parent=None, opener=None):
        super().__init__(parent)
        self.opener = opener or (lambda url: QDesktopServices.openUrl(QUrl(url)))
        self.setWindowTitle(t("about_title"))
        self.setMinimumWidth(px(440))
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(28), px(26), px(28), px(22))
        lay.setSpacing(px(8))
        self.logo = label()
        pm = QPixmap(asset("icon.png")).scaled(192, 192, Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation)
        pm.setDevicePixelRatio(2.0)    # 96x96 logik o'lcham, yuqori DPI'da tiniq
        self.logo.setPixmap(pm)
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.logo)
        title = label(APP_NAME, "H2")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        ver = label(t("app_ver", v=APP_VERSION), "Muted")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ver)
        desc = label(t("about_desc"), None, wrap=True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addSpacing(6)
        lay.addWidget(desc)
        lay.addSpacing(6)
        y, m, d = SINCE
        self.author = label(t("about_author", name=AUTHOR), "H3")
        self.author.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.author)
        self.since = label(t("about_since", d=d, m=t(f"month_{m}"), y=y), "Muted")
        self.since.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.since)
        lay.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.links = {}
        for icon, name, url in SOCIALS:
            b = button(name, None, icon, url)
            set_icon(b, 22)
            b.clicked.connect(lambda _=False, u=url: self.opener(u))
            row.addWidget(b)
            self.links[icon] = (b, url)
        row.addStretch(1)
        lay.addLayout(row)
        at = label("@" + USERNAME, "Small")
        at.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(at)
        lay.addSpacing(8)
        close = button(t("close"), "Primary")
        close.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(close)
        lay.addLayout(bottom)
        close.setFocus()
