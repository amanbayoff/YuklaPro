"""Ixcham gorizontal qator (artistlar, albomlar): kichik rasm + nom, sig'masa chetida ‹ › strelkalar."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from .images import ImageLoader
from .scale import px, set_icon
from .theme import fpx, qc
from .widgets import button, draw_image, label

IMG = 38                      # rasm (1.0 masshtabda)
TEXT_MIN, TEXT_MAX = 60, 128  # nom ustuni


class Card(QWidget):
    clicked = Signal(object)

    def __init__(self, data: dict, round_: bool = False, parent=None):
        super().__init__(parent)
        self.data = data
        self.round = round_
        self.selected = False
        self.title = data.get("name") or data.get("title") or ""
        self.sub = data.get("subtitle") or ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setAccessibleName(self.title)
        self.setToolTip("\n".join(x for x in (self.title, self.sub) if x))
        self.apply_scale()
        ImageLoader.instance().loaded.connect(self._loaded)

    def apply_scale(self):
        self.f_title, self.f_sub = QFont(self.font()), QFont(self.font())
        self.f_title.setPixelSize(fpx(13))
        self.f_title.setWeight(QFont.Weight.DemiBold)
        self.f_sub.setPixelSize(fpx(11))
        self.f_sub.setWeight(QFont.Weight.Normal)
        w = max(QFontMetrics(self.f_title).horizontalAdvance(self.title),
                QFontMetrics(self.f_sub).horizontalAdvance(self.sub)) + 2
        w = max(px(TEXT_MIN), min(px(TEXT_MAX), w))
        self.setFixedSize(px(5 + IMG + 9 + 12) + w, px(IMG + 10))
        self.update()

    def _loaded(self, url):
        if url == self.data.get("thumb"):
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        rad = box.height() / 2 if self.round else px(9)
        edge = "focus" if self.hasFocus() else "accent" if self.selected else "border"
        p.setPen(QPen(qc(edge), 2 if self.hasFocus() else 1))
        p.setBrush(qc("accent_soft" if self.selected else "surface3" if self.underMouse() else "surface"))
        p.drawRoundedRect(box, rad, rad)
        n, m = px(IMG), px(5)
        img = QRectF(m, (self.height() - n) / 2, n, n)
        draw_image(p, img, ImageLoader.instance().get(self.data.get("thumb", "")), px(6), circle=self.round,
                   placeholder="♫" if not self.round else "☺")
        x = m + n + px(9)
        w = self.width() - x - px(8)
        fm, fs = QFontMetrics(self.f_title), QFontMetrics(self.f_sub)
        y = (self.height() - fm.height() - (fs.height() if self.sub else 0)) / 2
        p.setFont(self.f_title)
        p.setPen(qc("accent" if self.selected else "text"))
        p.drawText(QRectF(x, y, w, fm.height()), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.title, Qt.TextElideMode.ElideRight, w))
        if self.sub:
            p.setFont(self.f_sub)
            p.setPen(qc("text2"))
            p.drawText(QRectF(x, y + fm.height(), w, fs.height()), Qt.AlignmentFlag.AlignVCenter,
                       fs.elidedText(self.sub, Qt.TextElideMode.ElideRight, w))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self.data)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit(self.data)
        else:
            super().keyPressEvent(e)


class Carousel(QWidget):
    item_clicked = Signal(object)

    def __init__(self, title: str, round_: bool = False, header: bool = False, parent=None):
        """title - ekran o'quvchisi uchun nom; header=True bo'lsa qator ustida sarlavha bo'lib ham ko'rinadi."""
        super().__init__(parent)
        self.round = round_
        self.cards: list[Card] = []
        self.setAccessibleName(title)
        self.btn_l = button("", "Icon", "left")
        self.btn_r = button("", "Icon", "right")
        for b in (self.btn_l, self.btn_r):
            set_icon(b, 18)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # klaviaturada kartalarning o'zi aylantiradi

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body = QWidget()
        self.body.setObjectName("ScrollBody")
        self.row = QHBoxLayout(self.body)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.addStretch(1)
        self.scroll.setWidget(self.body)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.head = QHBoxLayout()           # sarlavha qatori (artist sahifasi: albom filtri tugmasi ham shu yerda)
        if header:
            self.head.addWidget(label(title, "H3"))
            self.head.addStretch(1)
            lay.addLayout(self.head)
        line = QHBoxLayout()
        line.setSpacing(4)
        line.addWidget(self.scroll, 1)
        line.addWidget(self.btn_l)
        line.addWidget(self.btn_r)
        lay.addLayout(line)

        self.anim = QPropertyAnimation(self.scroll.horizontalScrollBar(), b"value", self)
        self.anim.setDuration(300)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.btn_l.clicked.connect(lambda: self._step(-1))
        self.btn_r.clicked.connect(lambda: self._step(1))
        sb = self.scroll.horizontalScrollBar()
        sb.rangeChanged.connect(self._update_buttons)
        sb.valueChanged.connect(self._update_buttons)
        self.relayout()

    def set_items(self, items: list[dict]):
        for c in self.cards:
            c.setParent(None)
            c.deleteLater()
        self.cards = []
        for d in items:
            c = Card(d, self.round)
            c.clicked.connect(self.item_clicked)
            self.row.insertWidget(self.row.count() - 1, c)
            self.cards.append(c)
        self.scroll.horizontalScrollBar().setValue(0)
        self.setVisible(bool(items))
        self._update_buttons()

    def relayout(self):
        """Masshtab o'zgardi: kartalar va qator balandligi."""
        for c in self.cards:
            c.apply_scale()
        self.row.setSpacing(px(8))
        self.layout().setSpacing(px(7))
        self.scroll.setFixedHeight(px(IMG + 10))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_buttons()

    def set_selected(self, key: str | None, field: str = "browseId"):
        for c in self.cards:
            c.selected = bool(key) and c.data.get(field) == key
            c.update()

    def _step(self, direction: int):
        sb = self.scroll.horizontalScrollBar()
        running = self.anim.state() == QPropertyAnimation.State.Running
        target = max(0, min(sb.maximum(), (self.anim.endValue() if running else sb.value())
                            + direction * int(self.scroll.viewport().width() * 0.8)))
        self.anim.stop()
        self.anim.setStartValue(sb.value())
        self.anim.setEndValue(target)
        self.anim.start()

    def _update_buttons(self, *_):
        sb = self.scroll.horizontalScrollBar()
        over = sum(c.width() for c in self.cards) + self.row.spacing() * max(0, len(self.cards) - 1) > self.width()
        for b, on in ((self.btn_l, sb.value() > 0), (self.btn_r, sb.value() < sb.maximum())):
            b.setVisible(over)          # joyi doim band: strelka paydo bo'lganda qator siljimasin
            b.setEnabled(on)

    def wheelEvent(self, e):
        """G'ildirak qatorni suradi (sahifaning o'zi aylanmaydi, shuning uchun hech narsaga xalaqit bermaydi)."""
        sb = self.scroll.horizontalScrollBar()
        self.anim.stop()
        sb.setValue(sb.value() - (e.angleDelta().x() or e.angleDelta().y()))
