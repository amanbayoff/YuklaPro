"""Vektor ikonlar (QPainter bilan chiziladi, rangni mavzuga moslab)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

_cache: dict[tuple, QIcon] = {}
_pm_cache: dict[tuple, QPixmap] = {}


def _stroke(p: QPainter, color: QColor, w: float = 1.8):
    pen = QPen(color, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _fill(p: QPainter, color: QColor):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)


def draw(p: QPainter, name: str, color: QColor):
    """24x24 koordinatalarda chizadi."""
    if name == "home":
        _stroke(p, color)
        path = QPainterPath(QPointF(3.5, 10.5))
        for x, y in ((12, 3.5), (20.5, 10.5), (20.5, 20.5), (14.5, 20.5), (14.5, 14.5),
                     (9.5, 14.5), (9.5, 20.5), (3.5, 20.5)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "search":
        _stroke(p, color)
        p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        p.drawLine(QPointF(15.5, 15.5), QPointF(20.5, 20.5))
    elif name == "download":
        _stroke(p, color)
        p.drawLine(QPointF(12, 3.5), QPointF(12, 15))
        p.drawPolyline([QPointF(6.5, 9.5), QPointF(12, 15), QPointF(17.5, 9.5)])
        p.drawLine(QPointF(4.5, 20), QPointF(19.5, 20))
    elif name == "settings":
        _stroke(p, color, 1.7)      # tishli g'ildirak: 8 tish, o'rtasida teshik
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        path = QPainterPath()
        for i in range(8):
            for k, (da, r) in enumerate(((-0.30, 7.2), (-0.19, 9.8), (0.19, 9.8), (0.30, 7.2))):
                a = i * math.pi / 4 + da
                pt = QPointF(12 + r * math.cos(a), 12 + r * math.sin(a))
                path.lineTo(pt) if i or k else path.moveTo(pt)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "play":
        _fill(p, color)
        path = QPainterPath(QPointF(7, 4))
        path.lineTo(19.5, 12)
        path.lineTo(7, 20)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "pause":
        _fill(p, color)
        p.drawRoundedRect(QRectF(6, 4.5, 4, 15), 1, 1)
        p.drawRoundedRect(QRectF(14, 4.5, 4, 15), 1, 1)
    elif name in ("next", "prev"):
        _fill(p, color)
        p.save()
        if name == "prev":
            p.translate(24, 0)
            p.scale(-1, 1)
        path = QPainterPath(QPointF(5, 4.5))
        path.lineTo(15.5, 12)
        path.lineTo(5, 19.5)
        path.closeSubpath()
        p.drawPath(path)
        p.drawRoundedRect(QRectF(16.5, 4.5, 2.8, 15), 1, 1)
        p.restore()
    elif name == "stop":
        _fill(p, color)
        p.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
    elif name == "mini":        # mini-pleer: katta oyna ichida o'ng pastda kichik oyna
        _stroke(p, color, 1.3)
        p.drawRoundedRect(QRectF(4, 6, 16, 12), 1.5, 1.5)
        _fill(p, color)
        p.drawRoundedRect(QRectF(11.5, 12, 6.5, 4.2), 1, 1)
    elif name == "more":
        _fill(p, color)
        for y in (5, 12, 19):
            p.drawEllipse(QPointF(12, y), 2, 2)
    elif name == "check":
        _stroke(p, color, 2.6)
        p.drawPolyline([QPointF(5, 12.5), QPointF(10, 17.5), QPointF(19.5, 7)])
    elif name == "sun":
        _stroke(p, color, 2.0)
        p.drawEllipse(QPointF(12, 12), 4.2, 4.2)
        for i in range(8):
            a = i * math.pi / 4
            p.drawLine(QPointF(12 + 7 * math.cos(a), 12 + 7 * math.sin(a)),
                       QPointF(12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a)))
    elif name == "moon":
        _stroke(p, color)
        outer = QPainterPath()
        outer.addEllipse(QPointF(12, 12), 8.5, 8.5)
        cut = QPainterPath()
        cut.addEllipse(QPointF(16.5, 8), 7.5, 7.5)
        p.drawPath(outer.subtracted(cut))
    elif name == "folder":
        _stroke(p, color, 2.0)
        path = QPainterPath(QPointF(3.5, 6.5))
        for x, y in ((9.5, 6.5), (11.5, 8.5), (20.5, 8.5), (20.5, 19), (3.5, 19)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "back":
        _stroke(p, color, 2.2)
        p.drawLine(QPointF(19.5, 12), QPointF(5, 12))
        p.drawPolyline([QPointF(11, 5.5), QPointF(4.5, 12), QPointF(11, 18.5)])
    elif name == "win_min":
        _stroke(p, color, 1.3)
        p.drawLine(QPointF(7, 12), QPointF(17, 12))
    elif name == "win_max":
        _stroke(p, color, 1.3)
        p.drawRoundedRect(QRectF(7, 7, 10, 10), 1.5, 1.5)
    elif name == "win_restore":
        _stroke(p, color, 1.3)
        p.drawRoundedRect(QRectF(7, 9, 8, 8), 1.5, 1.5)
        p.drawPolyline([QPointF(9.5, 7), QPointF(17, 7), QPointF(17, 14.5)])
    elif name == "win_close":
        _stroke(p, color, 1.3)
        p.drawLine(QPointF(7, 7), QPointF(17, 17))
        p.drawLine(QPointF(17, 7), QPointF(7, 17))
    elif name == "close":
        _stroke(p, color, 2.2)
        p.drawLine(QPointF(6, 6), QPointF(18, 18))
        p.drawLine(QPointF(18, 6), QPointF(6, 18))
    elif name in ("up", "down"):
        _stroke(p, color, 2.6)
        if name == "down":
            p.drawPolyline([QPointF(5.5, 9), QPointF(12, 15.5), QPointF(18.5, 9)])
        else:
            p.drawPolyline([QPointF(5.5, 15), QPointF(12, 8.5), QPointF(18.5, 15)])
    elif name in ("left", "right"):
        _stroke(p, color, 2.4)
        if name == "left":
            p.drawPolyline([QPointF(14.5, 5.5), QPointF(8, 12), QPointF(14.5, 18.5)])
        else:
            p.drawPolyline([QPointF(9.5, 5.5), QPointF(16, 12), QPointF(9.5, 18.5)])
    elif name == "volume":
        _fill(p, color)
        path = QPainterPath(QPointF(3.5, 9))
        for x, y in ((7.5, 9), (12.5, 4.5), (12.5, 19.5), (7.5, 15), (3.5, 15)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
        _stroke(p, color, 1.8)
        p.drawArc(QRectF(10, 7, 8, 10), -60 * 16, 120 * 16)
        p.drawArc(QRectF(10, 3.5, 11.5, 17), -60 * 16, 120 * 16)
    elif name == "link":
        _stroke(p, color)
        p.save()
        p.translate(12, 12)
        p.rotate(-45)
        p.drawRoundedRect(QRectF(-10, -3.5, 10, 7), 3.5, 3.5)
        p.drawRoundedRect(QRectF(0, -3.5, 10, 7), 3.5, 3.5)
        p.restore()
    elif name == "fullscreen":
        _stroke(p, color, 2.2)
        for pts in (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)),
                    ((20, 15), (20, 20), (15, 20)), ((9, 20), (4, 20), (4, 15))):
            p.drawPolyline([QPointF(*pt) for pt in pts])
    elif name == "reload":
        _stroke(p, color, 1.9)
        p.drawArc(QRectF(5, 5, 14, 14), 60 * 16, 290 * 16)
        p.drawPolyline([QPointF(15.5, 3.5), QPointF(16.5, 6.8), QPointF(13, 7.8)])
    elif name == "copy":
        _stroke(p, color, 2.0)
        p.drawRoundedRect(QRectF(8, 8, 12, 12), 2, 2)
        p.drawPolyline([QPointF(16, 5), QPointF(16, 4), QPointF(4, 4), QPointF(4, 16), QPointF(5, 16)])
    elif name == "report":  # nutq pufagi ichida undov
        _stroke(p, color, 2.0)
        path = QPainterPath(QPointF(6, 4))
        path.lineTo(18, 4)
        path.quadTo(21, 4, 21, 7)
        path.lineTo(21, 14)
        path.quadTo(21, 17, 18, 17)
        path.lineTo(11, 17)
        path.lineTo(6.5, 20.5)
        path.lineTo(7, 17)
        path.lineTo(6, 17)
        path.quadTo(3, 17, 3, 14)
        path.lineTo(3, 7)
        path.quadTo(3, 4, 6, 4)
        p.drawPath(path)
        p.drawLine(QPointF(12, 7.5), QPointF(12, 11))
        _fill(p, color)
        p.drawEllipse(QPointF(12, 13.6), 1.2, 1.2)
    elif name == "power":
        _stroke(p, color)
        p.drawArc(QRectF(4.5, 5, 15, 15), 125 * 16, 290 * 16)
        p.drawLine(QPointF(12, 3), QPointF(12, 11))
    elif name == "telegram":    # brend ranglarida (rang argumenti ishlatilmaydi)
        _fill(p, QColor("#29a9eb"))
        p.drawEllipse(QPointF(12, 12), 11, 11)
        _fill(p, QColor("white"))
        path = QPainterPath(QPointF(5.2, 11.6))
        path.lineTo(17.6, 6.8)
        path.lineTo(15.6, 17.2)
        path.lineTo(11.6, 14.4)
        path.lineTo(9.8, 16.6)
        path.lineTo(9.6, 13.4)
        path.closeSubpath()
        p.drawPath(path)
        _stroke(p, QColor("#29a9eb"), 1.1)
        p.drawLine(QPointF(9.6, 13.4), QPointF(16.2, 8.4))
    elif name == "instagram":
        from PySide6.QtGui import QLinearGradient
        g = QLinearGradient(QPointF(2, 22), QPointF(22, 2))
        g.setColorAt(0.0, QColor("#feda75"))
        g.setColorAt(0.35, QColor("#fa7e1e"))
        g.setColorAt(0.65, QColor("#d62976"))
        g.setColorAt(1.0, QColor("#4f5bd5"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(1.5, 1.5, 21, 21), 6, 6)
        _stroke(p, QColor("white"), 1.9)
        p.drawRoundedRect(QRectF(5.5, 5.5, 13, 13), 4, 4)
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        _fill(p, QColor("white"))
        p.drawEllipse(QPointF(16, 8), 0.9, 0.9)
    elif name == "tiktok":
        _fill(p, QColor("#111111"))
        p.drawRoundedRect(QRectF(1.5, 1.5, 21, 21), 6, 6)

        def note(dx, dy, col):
            _stroke(p, QColor(col), 2.2)
            p.drawLine(QPointF(12.6 + dx, 5 + dy), QPointF(12.6 + dx, 15 + dy))
            p.drawArc(QRectF(7 + dx, 12.2 + dy, 5.6, 5.6), -90 * 16, -270 * 16)
            p.drawArc(QRectF(12.6 + dx, 1.4 + dy, 5.2, 5.2), 180 * 16, 90 * 16)
        note(-0.7, -0.5, "#25f4ee")
        note(0.7, 0.5, "#fe2c55")
        note(0, 0, "white")
    elif name == "info":
        _stroke(p, color, 2.0)
        p.drawEllipse(QPointF(12, 12), 9, 9)
        p.drawLine(QPointF(12, 11), QPointF(12, 16.5))
        _fill(p, color)
        p.drawEllipse(QPointF(12, 7.8), 1.2, 1.2)
    elif name == "menu":
        _stroke(p, color)
        for y in (6.5, 12, 17.5):
            p.drawLine(QPointF(4.5, y), QPointF(19.5, y))


def pixmap(name: str, color: str | QColor, size: int = 24, dpr: float = 2.0) -> QPixmap:
    """Keshlanadi: qo'shiqlar ro'yxati har qatorda bir nechta belgi chizadi."""
    key = (name, QColor(color).rgba(), size, dpr)
    pm = _pm_cache.get(key)
    if pm is None:
        pm = QPixmap(int(size * dpr), int(size * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(size / 24.0, size / 24.0)
        draw(p, name, QColor(color))
        p.end()
        _pm_cache[key] = pm
    return pm


def icon(name: str, color: str | QColor, size: int = 24, off: str = "", on: str = "") -> QIcon:
    """off - o'chiq (disabled), on - tanlangan (checked) holat rangi."""
    key = (name, QColor(color).rgba(), size, off, on)
    ic = _cache.get(key)
    if ic is None:
        ic = QIcon(pixmap(name, color, size))
        if off:
            ic.addPixmap(pixmap(name, off, size), QIcon.Mode.Disabled)
        if on:
            for mode in (QIcon.Mode.Normal, QIcon.Mode.Active, QIcon.Mode.Selected):
                ic.addPixmap(pixmap(name, on, size), mode, QIcon.State.On)
        _cache[key] = ic
    return ic
