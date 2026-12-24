"""Umumiy kichik vidjetlar va chizish yordamchilari."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QCheckBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMenu, QMessageBox,
                               QPushButton, QSizePolicy, QStackedWidget, QWidget)

from . import icons
from .scale import px
from .theme import C, qc


def draw_image(p: QPainter, rect: QRectF, pm: QPixmap | None, radius: float = 4, circle: bool = False,
               placeholder: str = "♪"):
    """Rasmni markazdan kvadrat qilib qirqib, yumaloq burchak bilan chizadi."""
    path = QPainterPath()
    if circle:
        path.addEllipse(rect)
    else:
        path.addRoundedRect(rect, radius, radius)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.setClipPath(path)
    if pm is None or pm.isNull():
        p.fillRect(rect, qc("surface3"))
        p.setPen(qc("text3"))
        f = p.font()
        f.setPixelSize(int(rect.height() * 0.38))
        p.setFont(f)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, placeholder)
    else:
        w, h = float(pm.width()), float(pm.height())
        x0, y0 = 0.0, 0.0
        if abs(w / h - 4 / 3) < 0.05:  # YouTube hqdefault: 16:9 kadr qora chiziqlar ichida
            band = w * 9 / 16
            y0, h = (h - band) / 2, band
        tr = rect.width() / rect.height()
        if w / h > tr:
            sw = h * tr
            src = QRectF(x0 + (w - sw) / 2, y0, sw, h)
        else:
            sh = w / tr
            src = QRectF(x0, y0 + (h - sh) / 2, w, sh)
        p.drawPixmap(rect, pm, src)
    p.restore()


PLAYER_H = 82      # pastdagi pleer balandligi (1.0 masshtabda)


class Toast(QLabel):
    """Pastki o'ngda qisqa xabar (yuklash paneli va pleer tugmalarini yopmaydi)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setWordWrap(True)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._fade)
        self._eff = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._eff)
        self._anim = QPropertyAnimation(self._eff, b"opacity", self)
        self._anim.finished.connect(self.hide)

    def show_msg(self, text: str, ms: int = 3500, error: bool = False):
        self.setText(text)
        set_state(self, "error", error)
        w = min(px(420), self.fontMetrics().horizontalAdvance(text) + px(44))
        self.setFixedWidth(w)
        self.setFixedHeight(self.heightForWidth(w))
        par = self.parentWidget()
        self.move(par.width() - self.width() - px(22), par.height() - self.height() - px(PLAYER_H + 96))
        self._anim.stop()
        self._eff.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _fade(self):
        self._anim.stop()
        self._anim.setDuration(400)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()


class CurrentStack(QStackedWidget):
    """QStackedWidget, lekin minimal/afzal o'lcham faqat joriy sahifadan: yashirin sahifalar (masalan uzun
    sozlamalar bo'limi) oynani kattalashtirmasin - moslashuvchan oyna (ui/scale.py)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.currentChanged.connect(lambda _i: self.updateGeometry())

    def minimumSizeHint(self):
        w = self.currentWidget()
        return w.minimumSizeHint().expandedTo(w.minimumSize()) if w is not None else super().minimumSizeHint()

    def sizeHint(self):
        w = self.currentWidget()
        return w.sizeHint() if w is not None else super().sizeHint()


class ElideLabel(QLabel):
    """Bir qatorli matn: joy yetmasa oxiri "…" bilan qisqaradi (oynani kengaytirib yubormaydi).
    To'liq matn maslahatda (tooltip) ko'rinadi."""

    def __init__(self, text: str = "", name: str | None = None, parent=None):
        super().__init__(parent)
        if name:
            self.setObjectName(name)
        self._full = ""
        self._link = None          # (href, rang): matn havola sifatida (set_link)
        self._tip = ""             # doimiy maslahat (setToolTip); qisqargan bo'lsa to'liq matn ham qo'shiladi
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(1)
        self.setText(text)

    def setText(self, text: str):
        self._full = text or ""
        if self._link is not None:
            self._link = None
            self.setTextFormat(Qt.TextFormat.PlainText)
        super().setText(self._full)
        self._elide()

    def set_link(self, href: str, text: str, color: str = ""):
        """color - C dagi nom (mavzu almashsa yangilanadi) yoki rang. Havola: ko'rinadigan matn qisqaradi, HTML buzilmaydi (elidedText HTML manbasiga qo'llanmaydi)."""
        self._full = text or ""
        self._link = (href, color)
        self.setTextFormat(Qt.TextFormat.RichText)
        QLabel.setText(self, "")
        self._elide()

    def setToolTip(self, tip: str):
        self._tip = tip or ""
        self._elide()

    def text(self) -> str:
        return self._full

    def full_text(self) -> str:
        return self._full

    def is_elided(self) -> bool:
        return self._shown != self._full

    def minimumSizeHint(self):
        sh = super().minimumSizeHint()
        sh.setWidth(1)
        return sh

    def sizeHint(self):
        sh = super().sizeHint()
        sh.setWidth(min(sh.width(), self.fontMetrics().horizontalAdvance(self._full) + 4))
        return sh

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()

    _shown = ""

    def _elide(self):
        import html
        w = max(1, self.width() - 2)
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, w)
        self._shown = shown
        if self._link is not None:
            href, color = self._link
            style = f' style="color: {qc(color).name()};"' if color else ""
            out = f'<a href="{html.escape(href, quote=True)}"{style}>{html.escape(shown)}</a>'
        else:
            out = shown
        if out != QLabel.text(self):
            QLabel.setText(self, out)
        parts = [x for x in ((self._full if shown != self._full else ""), self._tip) if x]
        tip = "\n".join(parts)
        if QLabel.toolTip(self) != tip:
            QLabel.setToolTip(self, tip)


def set_state(w: QWidget, prop: str, value):
    """QSS dagi [prop="..."] tanlagichi uchun xususiyat (o'zgarsa uslub qayta qo'llanadi)."""
    if w.property(prop) != value:
        w.setProperty(prop, value)
        w.style().unpolish(w)
        w.style().polish(w)


def menu(parent=None) -> QMenu:
    """Burchaklari yumaloq menyu (orqasida to'rtburchak fon ko'rinmaydi)."""
    m = QMenu(parent)
    m.setWindowFlags(m.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
    m.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    return m


class CheckBox(QCheckBox):
    """QCheckBox, lekin uzun matn keyingi qatorga o'tadi (kesilmaydi)."""

    def __init__(self, text: str):
        super().__init__()
        self.setAccessibleName(text)
        lb = label(text, wrap=True)
        lb.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._lay = QHBoxLayout(self)
        self._lay.addWidget(lb)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self._fit()

    def _fit(self):
        self._lay.setContentsMargins(px(26), px(2), px(2), px(2))

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.StyleChange and hasattr(self, "_lay"):
            self._fit()

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        return self._lay.sizeHint()

    def minimumSizeHint(self):
        return self._lay.minimumSize()


def label(text: str = "", name: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


def button(text: str = "", name: str | None = None, icon_name: str | None = None,
           tooltip: str = "") -> QPushButton:
    b = QPushButton(" " + text if icon_name and text else text)      # QSS belgi bilan matn orasini bera olmaydi
    if name:
        b.setObjectName(name)
    if tooltip:
        b.setToolTip(tooltip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)     # fokus halqasi faqat klaviaturada (sichqoncha bosganda emas)
    if icon_name:
        b.setProperty("icon_name", icon_name)
        refresh_icon(b)
    return b


def refresh_icon(b: QPushButton, color: str | None = None):
    name = b.property("icon_name")
    if name:
        kind = b.objectName()
        col = color or C["accent_fg" if kind in ("Primary", "Play") else "text2" if kind == "Nav" else "text"]
        b.setIcon(icons.icon(name, col, 20, C["off"], C["accent"] if kind == "Nav" else ""))


def refresh_icons(root: QWidget):
    for b in root.findChildren(QPushButton):
        refresh_icon(b)


def hsep() -> QFrame:
    f = QFrame()
    f.setObjectName("Sep")
    f.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    return f


def hbox(*widgets, spacing: int = 8, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, int):
            lay.addSpacing(w)
        else:
            lay.addWidget(w)
    return lay


def ask(parent, title: str, text: str) -> bool:
    """Ha/Yo'q savoli (tugmalar tanlangan tilda)."""
    from app.i18n import t
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIconPixmap(icons.pixmap("info", C["accent"], 36))
    yes = box.addButton(t("yes"), QMessageBox.ButtonRole.YesRole)
    yes.setObjectName("Primary")
    yes.style().polish(yes)            # nom uslub qo'llangandan keyin berildi
    box.addButton(t("no"), QMessageBox.ButtonRole.NoRole)
    box.setDefaultButton(yes)
    box.exec()
    return box.clickedButton() is yes
